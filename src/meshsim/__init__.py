"""Mesh network simulator (NetworkX topology + SimPy time).

Modules (mirroring Fig. 1 of the paper):
    network.py    nodes, positions, links, loss model
    protocol.py   OGM reception windows, TQ metric, routing table
    traffic.py    data packets from sources to the gateway (and attacker drops)
    simulation.py SimPy event loop tying the above together over time
    scenarios.py  fault injection (S1..S7)
    metrics.py    PDR, delay, recovery time, overhead -> CSV
    twin.py       digital twin used by the validator
"""
