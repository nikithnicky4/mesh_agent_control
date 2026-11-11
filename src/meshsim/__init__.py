"""Mesh network simulator (NetworkX topology + SimPy time).

Modules (mirroring Fig. 1 of the paper):
    network.py    nodes, positions, links, loss model
    protocol.py   OGM flooding, TQ metric, routing table
    traffic.py    data packets from sources to the gateway
    scenarios.py  fault injection (S1..S7)
    metrics.py    PDR, delay, recovery time, overhead -> CSV
    twin.py       digital twin used by the validator
"""
