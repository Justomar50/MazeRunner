import heapq

# Cardinal grid directions: Up, Right, Down, Left
CARDINAL_DIRS = [(0, -1), (1, 0), (0, 1), (-1, 0)]


def manhattan_distance(point_a, point_b):
    """Heuristic h(n): Manhattan distance between two grid cells."""
    return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])


def astar_search(start, goal, maze):
    """
    Computes the optimal shortest path from start to goal using A* Search:
        f(n) = g(n) + h(n)
    Returns (path, nodes_explored) where path is a list of (x, y) tuples.
    """
    rows = len(maze)
    cols = len(maze[0])

    open_heap = []
    tie_breaker = 0
    start_h = manhattan_distance(start, goal)
    heapq.heappush(open_heap, (start_h, tie_breaker, start))

    came_from = {}
    g_cost = {start: 0}
    closed_set = set()
    nodes_explored = 0

    while open_heap:
        _, _, current = heapq.heappop(open_heap)
        if current in closed_set:
            continue

        closed_set.add(current)
        nodes_explored += 1

        if current == goal:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path, nodes_explored

        for dx, dy in CARDINAL_DIRS:
            nx, ny = current[0] + dx, current[1] + dy
            neighbor = (nx, ny)
            if 0 <= nx < cols and 0 <= ny < rows and maze[ny][nx] == 0 and neighbor not in closed_set:
                tentative_g = g_cost[current] + 1
                if tentative_g < g_cost.get(neighbor, float("inf")):
                    came_from[neighbor] = current
                    g_cost[neighbor] = tentative_g
                    f_score = tentative_g + manhattan_distance(neighbor, goal)
                    tie_breaker += 1
                    heapq.heappush(open_heap, (f_score, tie_breaker, neighbor))

    return [], nodes_explored


def compute_hunter_step(hunter_pos, runner_pos, maze):
    """
    Determines the next single-tile movement delta (dx, dy) for the Hunter,
    along with the computed A* path and number of explored nodes for HUD/visualization.
    """
    start = (int(hunter_pos[0]), int(hunter_pos[1]))
    goal = (int(runner_pos[0]), int(runner_pos[1]))

    path, nodes_explored = astar_search(start, goal, maze)

    if len(path) > 1:
        next_x, next_y = path[1]
        return (next_x - start[0], next_y - start[1]), path, nodes_explored

    return (0, 0), path, nodes_explored
