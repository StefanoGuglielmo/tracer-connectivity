"""Network of connections (Fig6)."""

import numpy as np

from .style import TEXT, median_label, not_available, plt

def figure_network(tables, scale="log", min_n=1, layout="spring", only=None, top_edges=0):
    """Node = region, arrow = connection, width and colour = median strength.
    Positions are not anatomical; arrows show anterograde labelling only."""
    import networkx as nx
    from matplotlib.colors import LogNorm, Normalize

    meta = tables["metadata"]
    connections = tables["strength_cells"]
    names = list(dict.fromkeys(list(meta["sources"]) + list(meta["targets"])))
    edges = connections[(connections["source"] != connections["target"])
                        & (connections["n_valid"] >= max(1, min_n))
                        & (connections["median"] > 0)]
    if edges.empty:
        return not_available("No inter-regional connection with data to draw.")
    # colour/width scale from all connections, so per-region networks are comparable
    all_values = edges["median"].to_numpy(float)
    log = scale == "log" and all_values.min() > 0 and all_values.min() < all_values.max()
    norm = (LogNorm(all_values.min(), all_values.max()) if log
            else Normalize(0, all_values.max()))
    if top_edges and top_edges > 0:   # keep only the strongest connections (backbone)
        edges = edges.nlargest(top_edges, "median")
    if only:   # connections of one region: outgoing and incoming
        edges = edges[(edges["source"] == only) | (edges["target"] == only)]
        names = [n for n in names if n == only or n in set(edges["source"]) | set(edges["target"])]
        if edges.empty:
            return not_available(f"No connection of {only} with data to draw.")
    values = edges["median"].to_numpy(float)

    graph = nx.DiGraph()
    graph.add_nodes_from(names)
    for _, e in edges.iterrows():
        level = float(np.clip(norm(e["median"]), 0, 1))
        graph.add_edge(e["source"], e["target"], level=level, median=float(e["median"]))

    if layout == "circular":
        pos = nx.circular_layout(graph)
    else:
        undirected = nx.Graph()
        undirected.add_nodes_from(names)
        for a, b, d in graph.edges(data=True):
            w = 0.1 + d["level"]
            if undirected.has_edge(a, b):
                undirected[a][b]["weight"] += w
            else:
                undirected.add_edge(a, b, weight=w)
        pos = nx.spring_layout(undirected, weight="weight", seed=1, iterations=500,
                               k=3.2 / np.sqrt(max(len(names), 1)))

    side = min(7.0 + 0.45 * max(len(names) - 5, 0), 14.0)   # more room for more regions
    fig, ax = plt.subplots(figsize=(side + 1.0, side))
    cmap = plt.get_cmap("Blues")
    ordered = sorted(graph.edges(data=True), key=lambda e: e[2]["level"])
    node_size = 2200

    def width(level):
        return 0.4 + 5.6 * level

    def colour(level):
        return cmap(0.12 + 0.88 * level)

    nx.draw_networkx_edges(
        graph, pos, ax=ax, edgelist=[(a, b) for a, b, _ in ordered],
        width=[width(d["level"]) for _, _, d in ordered],
        edge_color=[colour(d["level"]) for _, _, d in ordered],
        arrows=True, arrowstyle="-|>",
        arrowsize=[6 + 10 * d["level"] for _, _, d in ordered],
        connectionstyle="arc3,rad=0.18", node_size=node_size, min_source_margin=4,
        min_target_margin=6)
    nx.draw_networkx_nodes(graph, pos, ax=ax, node_size=node_size, node_color="white",
                           edgecolors=TEXT, linewidths=1.4)
    nx.draw_networkx_labels(graph, pos, ax=ax, font_size=11.5, font_color=TEXT)
    ax.axis("off")
    ax.margins(0.15)
    from matplotlib.lines import Line2D
    refs = ([values.min(), float(np.sqrt(values.min() * values.max())), values.max()] if log
            else [values.min(), (values.min() + values.max()) / 2, values.max()])
    handles = [Line2D([], [], lw=width(float(np.clip(norm(v), 0, 1))),
                      color=colour(float(np.clip(norm(v), 0, 1))), label=f"{v:.3g}")
               for v in refs]
    ax.legend(handles=handles, title="Median strength", loc="lower left", frameon=False,
              bbox_to_anchor=(0.0, -0.08), handlelength=3.2, ncol=3)
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    bar = fig.colorbar(sm, ax=ax, fraction=0.04, pad=0.02)
    bar.set_label(median_label(meta) + (" (log)" if log else ""))
    bar.outline.set_visible(False)
    return fig
