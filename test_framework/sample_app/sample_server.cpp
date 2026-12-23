// sample_server.cpp - a tiny TCP server used to demo the Python test framework.
//
// Usage: sample_server --port N --output-dir DIR [--name NAME] [--fail-startup]
//
// Protocol (one line per request, one line per reply):
//   PING    -> PONG
//   STATUS  -> state=RUNNING clients=<n> requests=<n> name=<name>
//   VERSION -> 1.0.0
//   QUIT    -> BYE   (server shuts down gracefully)
//
// On SIGTERM/SIGINT/QUIT it writes DIR/summary.txt and exits with code 0.
#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

#include <atomic>
#include <csignal>
#include <cstring>
#include <fstream>
#include <iostream>
#include <map>
#include <string>
#include <vector>

static std::atomic<bool> g_stop{false};
static void on_signal(int) { g_stop = true; }

int main(int argc, char** argv) {
    int port = 0;
    std::string out_dir = ".", name = "sample";
    bool fail_startup = false;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--port" && i + 1 < argc) port = std::stoi(argv[++i]);
        else if (a == "--output-dir" && i + 1 < argc) out_dir = argv[++i];
        else if (a == "--name" && i + 1 < argc) name = argv[++i];
        else if (a == "--fail-startup") fail_startup = true;
    }
    std::cout << "Starting sample_server v1.0.0 name=" << name << std::endl;
    if (fail_startup || port <= 0) {
        std::cerr << "ERROR: startup failed (port=" << port << ")" << std::endl;
        return 2;
    }

    std::signal(SIGTERM, on_signal);
    std::signal(SIGINT, on_signal);

    int srv = socket(AF_INET, SOCK_STREAM, 0);
    int yes = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = htons(port);
    if (bind(srv, (sockaddr*)&addr, sizeof(addr)) < 0 || listen(srv, 16) < 0) {
        std::cerr << "ERROR: cannot bind port " << port << ": " << strerror(errno) << std::endl;
        return 3;
    }
    std::ofstream(out_dir + "/status.txt") << "state=RUNNING\n";
    std::cout << "Server listening on port " << port << std::endl;

    std::vector<pollfd> fds{{srv, POLLIN, 0}};
    std::map<int, std::string> buffers;
    long requests = 0;

    while (!g_stop) {
        int n = poll(fds.data(), fds.size(), 200);
        if (n <= 0) continue;
        for (size_t i = 0; i < fds.size(); ++i) {
            if (!(fds[i].revents & (POLLIN | POLLHUP))) continue;
            if (fds[i].fd == srv) {
                int c = accept(srv, nullptr, nullptr);
                if (c >= 0) {
                    fds.push_back({c, POLLIN, 0});
                    std::cout << "Client connected (clients=" << fds.size() - 1 << ")" << std::endl;
                }
                continue;
            }
            char buf[512];
            ssize_t r = read(fds[i].fd, buf, sizeof(buf));
            if (r <= 0) {
                close(fds[i].fd);
                buffers.erase(fds[i].fd);
                fds.erase(fds.begin() + i--);
                std::cout << "Client disconnected (clients=" << fds.size() - 1 << ")" << std::endl;
                continue;
            }
            std::string& b = buffers[fds[i].fd];
            b.append(buf, r);
            size_t pos;
            while ((pos = b.find('\n')) != std::string::npos) {
                std::string cmd = b.substr(0, pos);
                b.erase(0, pos + 1);
                if (!cmd.empty() && cmd.back() == '\r') cmd.pop_back();
                ++requests;
                std::cout << "Request: " << cmd << std::endl;
                std::string reply;
                if (cmd == "PING") reply = "PONG";
                else if (cmd == "STATUS")
                    reply = "state=RUNNING clients=" + std::to_string(fds.size() - 1) +
                            " requests=" + std::to_string(requests) + " name=" + name;
                else if (cmd == "VERSION") reply = "1.0.0";
                else if (cmd == "QUIT") { reply = "BYE"; g_stop = true; }
                else reply = "ERR unknown command";
                reply += "\n";
                (void)!write(fds[i].fd, reply.data(), reply.size());
            }
        }
    }

    std::cout << "Shutdown requested" << std::endl;
    for (auto& p : fds) close(p.fd);
    std::ofstream(out_dir + "/summary.txt") << "requests=" << requests << "\nstate=STOPPED\n";
    std::cout << "Server stopped, total requests=" << requests << std::endl;
    return 0;
}
