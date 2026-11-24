import math 
from multiprocessing import Process, Queue
import numpy as np 
import numpy.typing as npt 

from .utils import tour_length, two_opt_neighbor

def find_initial_temp(N, dist_matrix):
    """
    Find the initial temperature such that the probability of 
    choosing a solution that is worse than the current
    solution is 0.8.
    """
    rng = np.random.default_rng()
    current = rng.permutation(N)
    current_cost = tour_length(current, dist_matrix)
    avg_cost = 0.0
    cnt = 0

    for _ in range(1000):
        candidate = two_opt_neighbor(current)
        candidate_cost = tour_length(candidate, dist_matrix)

        delta = candidate_cost - current_cost 
        if delta > 0:
            cnt += 1
            avg_cost += delta 

    return -(avg_cost / cnt) / math.log(0.8) if cnt else 1.0

def perform_annealing(dist_matrix, alpha, steps_per_temp):
    N = dist_matrix.shape[0]

    rng = np.random.default_rng()
    current = rng.permutation(N)
    current_cost = tour_length(current, dist_matrix)

    best_cost = current_cost 

    perms = [current.tolist()]
    costs = [current_cost]

    temp = find_initial_temp(N, dist_matrix)
    min_temp = temp * 0.001
    while temp > min_temp:
        for _ in range(steps_per_temp):
            candidate = two_opt_neighbor(current)
            candidate_cost = tour_length(candidate, dist_matrix)

            delta = candidate_cost - current_cost 
            if delta <= 0 or rng.random() < math.exp(-delta / temp):
                current = candidate 
                current_cost = candidate_cost 

                if current_cost < costs[-1]:
                    costs.append(current_cost)
                    perms.append(current.copy().tolist())

                if current_cost < best_cost: 
                    best_cost = current_cost 

        temp = temp * alpha 

    return perms, costs 

def annealing_worker(inbox, outbox, dist_matrix, iterations: int, worker_temp):
    rng = np.random.default_rng()
    while (tour := inbox.get()) is not None:
        current_tour = tour
        current_cost = tour_length(current_tour, dist_matrix)

        best_tour = current_tour.copy()
        best_cost = current_cost

        for _ in range(iterations):
            candidate = two_opt_neighbor(current_tour)
            candidate_cost = tour_length(candidate, dist_matrix)

            delta = candidate_cost - current_cost
            if delta < 0 or rng.random() < math.exp(-delta / worker_temp):
                current_tour = candidate
                current_cost = candidate_cost 

                if current_cost < best_cost:
                    best_tour = current_tour.copy()
                    best_cost = current_cost 

        outbox.put((worker_temp, current_tour, current_cost, best_tour, best_cost))

def perform_annealing_mp(dist_matrix, num_workers: int, epochs: int, temps):
    N = dist_matrix.shape[0]

    inbox = []
    for _ in range(num_workers):
        inbox.append(Queue())

    rng = np.random.default_rng()
    for i in range(num_workers):
        inbox[i].put(rng.permutation(N))

    outbox = Queue(maxsize=num_workers)

    processes = [
        Process(
            target=annealing_worker,
            args=(inbox[i], outbox, dist_matrix, 1000, temps[i])
        )
        for i in range(num_workers)
    ]

    for process in processes:
        process.start()

    perms, costs = [], []

    for epoch in range(epochs):
        tours = {}      

        epoch_best_tour = None
        epoch_best_cost = math.inf 
        for _ in range(num_workers):
            worker_temp, worker_tour, worker_cost, worker_best_tour, worker_best_cost = outbox.get()
            tours[worker_temp] = (worker_tour, worker_cost)

            if worker_best_cost < epoch_best_cost:
                epoch_best_tour = worker_best_tour 
                epoch_best_cost = worker_best_cost  

        if len(costs) == 0 or epoch_best_cost < costs[-1]:
            perms.append(epoch_best_tour.tolist())
            costs.append(float(epoch_best_cost))

        for i in range(epoch % 2, num_workers - 1, 2):
            t_i, t_j = temps[i], temps[i + 1]
            c_i, c_j = tours[t_i][1], tours[t_j][1]

            exponent = (1. / t_i - 1. / t_j) * (c_i - c_j)
            p_swap = math.exp(min(0, exponent))

            if rng.random() < p_swap:
                tours[t_i], tours[t_j] = tours[t_j], tours[t_i]

        for i in range(num_workers):
            if epoch == epochs - 1:
                inbox[i].put(None)
            else:    
                inbox[i].put(tours[temps[i]][0])

    for i in range(num_workers):
        processes[i].join()

    return perms, costs

