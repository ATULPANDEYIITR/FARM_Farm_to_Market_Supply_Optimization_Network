#include <algorithm>
#include <cstdint>
#include <functional>
#include <iostream>
#include <limits>
#include <queue>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

struct Edge {
    int to;
    int reverse;
    std::int64_t capacity;
    std::int64_t cost;
};

class MinCostFlow {
public:
    explicit MinCostFlow(int node_count) : graph_(static_cast<std::size_t>(node_count)) {
        if (node_count <= 1) {
            throw std::invalid_argument("The graph must contain at least two nodes.");
        }
    }

    void add_edge(int from, int to, std::int64_t capacity, std::int64_t cost) {
        if (from < 0 || to < 0 || from >= static_cast<int>(graph_.size()) ||
            to >= static_cast<int>(graph_.size()) || from == to) {
            throw std::invalid_argument("An edge contains an invalid node index.");
        }
        if (capacity < 0 || cost < 0) {
            throw std::invalid_argument("Forward capacity and cost must be non-negative.");
        }
        const int forward_reverse = static_cast<int>(graph_[static_cast<std::size_t>(to)].size());
        const int backward_reverse = static_cast<int>(graph_[static_cast<std::size_t>(from)].size());
        graph_[static_cast<std::size_t>(from)].push_back({to, forward_reverse, capacity, cost});
        graph_[static_cast<std::size_t>(to)].push_back({from, backward_reverse, 0, -cost});
    }

    std::pair<std::int64_t, std::int64_t> solve(int source, int sink) {
        const int node_count = static_cast<int>(graph_.size());
        if (source < 0 || sink < 0 || source >= node_count || sink >= node_count || source == sink) {
            throw std::invalid_argument("Source and sink must be distinct valid nodes.");
        }
        constexpr std::int64_t infinity = std::numeric_limits<std::int64_t>::max() / 4;
        std::vector<std::int64_t> potential(static_cast<std::size_t>(node_count), 0);
        std::int64_t total_flow = 0;
        std::int64_t total_cost = 0;

        while (true) {
            std::vector<std::int64_t> distance(static_cast<std::size_t>(node_count), infinity);
            std::vector<int> previous_node(static_cast<std::size_t>(node_count), -1);
            std::vector<int> previous_edge(static_cast<std::size_t>(node_count), -1);
            using QueueItem = std::pair<std::int64_t, int>;
            std::priority_queue<QueueItem, std::vector<QueueItem>, std::greater<QueueItem>> queue;
            distance[static_cast<std::size_t>(source)] = 0;
            queue.push({0, source});

            while (!queue.empty()) {
                const auto [current_distance, node] = queue.top();
                queue.pop();
                if (current_distance != distance[static_cast<std::size_t>(node)]) {
                    continue;
                }
                const auto& edges = graph_[static_cast<std::size_t>(node)];
                for (std::size_t edge_index = 0; edge_index < edges.size(); ++edge_index) {
                    const Edge& edge = edges[edge_index];
                    if (edge.capacity <= 0) {
                        continue;
                    }
                    const std::int64_t reduced_cost = edge.cost + potential[static_cast<std::size_t>(node)] -
                                                      potential[static_cast<std::size_t>(edge.to)];
                    if (reduced_cost < 0) {
                        throw std::logic_error("Reduced-cost invariant was violated.");
                    }
                    const std::int64_t candidate = current_distance + reduced_cost;
                    if (candidate < distance[static_cast<std::size_t>(edge.to)]) {
                        distance[static_cast<std::size_t>(edge.to)] = candidate;
                        previous_node[static_cast<std::size_t>(edge.to)] = node;
                        previous_edge[static_cast<std::size_t>(edge.to)] = static_cast<int>(edge_index);
                        queue.push({candidate, edge.to});
                    }
                }
            }

            if (distance[static_cast<std::size_t>(sink)] == infinity) {
                break;
            }
            for (int node = 0; node < node_count; ++node) {
                if (distance[static_cast<std::size_t>(node)] != infinity) {
                    potential[static_cast<std::size_t>(node)] += distance[static_cast<std::size_t>(node)];
                }
            }

            std::int64_t increment = infinity;
            for (int node = sink; node != source; node = previous_node[static_cast<std::size_t>(node)]) {
                const int parent = previous_node[static_cast<std::size_t>(node)];
                if (parent < 0) {
                    increment = 0;
                    break;
                }
                const Edge& edge = graph_[static_cast<std::size_t>(parent)][static_cast<std::size_t>(previous_edge[static_cast<std::size_t>(node)])];
                increment = std::min(increment, edge.capacity);
            }
            if (increment <= 0) {
                break;
            }

            std::int64_t path_cost = 0;
            for (int node = sink; node != source; node = previous_node[static_cast<std::size_t>(node)]) {
                const int parent = previous_node[static_cast<std::size_t>(node)];
                const int edge_index = previous_edge[static_cast<std::size_t>(node)];
                Edge& edge = graph_[static_cast<std::size_t>(parent)][static_cast<std::size_t>(edge_index)];
                path_cost += edge.cost;
                edge.capacity -= increment;
                graph_[static_cast<std::size_t>(node)][static_cast<std::size_t>(edge.reverse)].capacity += increment;
            }
            total_flow += increment;
            total_cost += increment * path_cost;
        }
        return {total_flow, total_cost};
    }

private:
    std::vector<std::vector<Edge>> graph_;
};

std::pair<std::int64_t, std::int64_t> run_demo() {
    // Node layout: source, two farms, two markets, sink.
    MinCostFlow solver(6);
    constexpr int source = 0;
    constexpr int farm_north = 1;
    constexpr int farm_south = 2;
    constexpr int market_city = 3;
    constexpr int market_capital = 4;
    constexpr int sink = 5;

    solver.add_edge(source, farm_north, 100, 0);
    solver.add_edge(source, farm_south, 80, 0);
    solver.add_edge(market_city, sink, 90, 0);
    solver.add_edge(market_capital, sink, 90, 0);
    solver.add_edge(farm_north, market_city, 70, 400);
    solver.add_edge(farm_north, market_capital, 50, 600);
    solver.add_edge(farm_south, market_city, 60, 500);
    solver.add_edge(farm_south, market_capital, 80, 300);
    return solver.solve(source, sink);
}

}  // namespace

int main(int argc, char* argv[]) {
    const std::string command = argc > 1 ? argv[1] : "--demo";
    try {
        const auto [flow, cost_paise] = run_demo();
        if (command == "--self-test") {
            if (flow != 180 || cost_paise != 74000) {
                std::cerr << "Native optimizer self-test failed: flow=" << flow
                          << ", cost_paise=" << cost_paise << '\n';
                return 1;
            }
            std::cout << "Native optimizer self-test passed. Flow: " << flow
                      << " kg; modeled cost: INR " << static_cast<double>(cost_paise) / 100.0 << ".\n";
            return 0;
        }
        if (command != "--demo" && command != "--help") {
            std::cerr << "Usage: farm_optimizer [--demo|--self-test|--help]\n";
            return 2;
        }
        if (command == "--help") {
            std::cout << "FARM native minimum-cost-flow reference solver\n"
                      << "Usage: farm_optimizer [--demo|--self-test|--help]\n";
            return 0;
        }
        std::cout << "FARM native reference optimization\n"
                  << "Allocated volume : " << flow << " kg\n"
                  << "Estimated cost   : INR " << static_cast<double>(cost_paise) / 100.0 << "\n"
                  << "Model             : capacitated minimum-cost flow\n"
                  << "Note              : deterministic synthetic example; not a live dispatch plan\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "FARM native solver error: " << error.what() << '\n';
        return 1;
    }
}
