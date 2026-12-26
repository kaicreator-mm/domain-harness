"""B03 ``GraphQueryElement`` 补充行为测试：BFS 展开、访问计数口径、平行边/环/自边与四种限额边界。"""
from __future__ import annotations

from domain_harness.base import UNDEFINED

from .query_test_support import expect_query_error

CHAIN = [{"from": "A", "to": "B", "type": "r"}, {"from": "B", "to": "C", "type": "r"}]


def _search(edges, options):
    from domain_harness.query import GraphQueryElement

    return GraphQueryElement().search(edges, options)


def _lim(max_depth=3, max_visited=100, max_returned=10):
    return {"maxDepth": max_depth, "maxVisited": max_visited, "maxReturned": max_returned}


def test_chain_exact_bfs_paths_and_visited_count() -> None:
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim()})
    assert res == {
        "paths": [
            {"nodes": ["A", "B"], "edgeTypes": ["r"]},
            {"nodes": ["A", "B", "C"], "edgeTypes": ["r", "r"]},
        ],
        "visited": 6,
        "complete": True,
        "truncated": False,
    }
    assert "truncationReason" not in res


def test_max_visited_exact_touch_vs_minus_one_and_minus_two() -> None:
    # maxVisited=6：A(2)+B(2)+C(2)=6 次边检查完成且队列耗尽，complete=True
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim(max_visited=6)})
    assert res["complete"] is True and res["visited"] == 6 and "truncationReason" not in res

    # maxVisited=5：两条路径都已发现，但展开 C 时第2条边循环头触发 VISIT_LIMIT，不能宣称完备
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim(max_visited=5)})
    assert res["complete"] is False and res["truncated"] is True
    assert res["truncationReason"] == "VISIT_LIMIT" and res["visited"] == 5 and len(res["paths"]) == 2

    # maxVisited=4：C 的第1条边还没检查就触发 VISIT_LIMIT
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim(max_visited=4)})
    assert res["complete"] is False and res["truncationReason"] == "VISIT_LIMIT" and res["visited"] == 4
    assert len(res["paths"]) == 2


def test_max_depth_boundaries_control_expansion_and_visited() -> None:
    # maxDepth=1：B 节点 types.length=1>=1 不展开 → 只检查 A 的2条边
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim(max_depth=1)})
    assert res == {"paths": [{"nodes": ["A", "B"], "edgeTypes": ["r"]}], "visited": 2, "complete": True, "truncated": False}
    # maxDepth=2：C 不展开 → A+B 共4次边检查
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim(max_depth=2)})
    assert res["visited"] == 4 and len(res["paths"]) == 2 and res["complete"] is True


def test_max_returned_exact_vs_one_over_does_not_append_overflow_path() -> None:
    # maxReturned=1：发现第2条路径时 paths.length(1) >= 1 直接 RESULT_LIMIT，paths 只含第1条且 visited=4
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim(max_returned=1)})
    assert res == {
        "paths": [{"nodes": ["A", "B"], "edgeTypes": ["r"]}],
        "visited": 4, "complete": False, "truncated": True, "truncationReason": "RESULT_LIMIT",
    }
    # maxReturned=2 恰好等于总路径数 → complete=True，visited=6
    res = _search(CHAIN, {"start": "A", "direction": "OUT", "limits": _lim(max_returned=2)})
    assert res["complete"] is True and len(res["paths"]) == 2 and res["visited"] == 6


def test_directions_parallel_edges_and_relation_types_visited_semantics() -> None:
    edges_p = [
        {"from": "A", "to": "B", "type": "x"},
        {"from": "B", "to": "A", "type": "r"},
        {"from": "A", "to": "B", "type": "r"},
    ]
    # BOTH：首条平行边决定发现类型 edgeTypes=['x']，后续平行边因 seen 被跳过但 visited 仍全计（3 条）
    res = _search(edges_p, {"start": "A", "direction": "BOTH", "limits": _lim(max_depth=1)})
    assert res == {"paths": [{"nodes": ["A", "B"], "edgeTypes": ["x"]}], "visited": 3, "complete": True, "truncated": False}

    # relationTypes=['r'] 过滤掉 x，第2条反向边 B->A 在 BOTH 下 from='A'? 否，to='A' 命中 → next=from='B'
    res = _search(edges_p, {"start": "A", "direction": "BOTH", "relationTypes": ["r"], "limits": _lim(max_depth=1)})
    assert res == {"paths": [{"nodes": ["A", "B"], "edgeTypes": ["r"]}], "visited": 3, "complete": True, "truncated": False}

    # IN 方向只沿 to=='A' 的边反向走
    res = _search(edges_p, {"start": "A", "direction": "IN", "limits": _lim(max_depth=1)})
    assert res["paths"] == [{"nodes": ["A", "B"], "edgeTypes": ["r"]}] and res["visited"] == 3


def test_cycles_self_loops_and_reverse_edges_dedup() -> None:
    edges = [
        {"from": "A", "to": "A", "type": "self"},
        {"from": "A", "to": "B", "type": "f"},
        {"from": "B", "to": "A", "type": "back"},
        {"from": "B", "to": "B", "type": "selfB"},
    ]
    res = _search(edges, {"start": "A", "direction": "OUT", "limits": _lim(max_depth=5)})
    assert res["paths"] == [{"nodes": ["A", "B"], "edgeTypes": ["f"]}]
    # A 展开扫4边(visited=4)，B 入队但 B 展开再扫4边(visited=8)
    assert res["visited"] == 8 and res["complete"] is True


def test_target_intermediate_nodes_not_emitted_and_missing_vs_undefined_vs_null() -> None:
    edges = CHAIN + [{"from": "A", "to": "D", "type": "other"}]
    # target='C'：中间节点 B 与非目标分支 D 不产出路径，只产出命中 target 的那一条
    res = _search(edges, {"start": "A", "target": "C", "direction": "OUT", "limits": _lim()})
    assert res["paths"] == [{"nodes": ["A", "B", "C"], "edgeTypes": ["r", "r"]}] and res["complete"] is True

    # target 缺失 与 target=base.UNDEFINED 等价（都视为未指定）；target=None（JS null）非法
    base_opts = {"start": "A", "direction": "OUT", "limits": _lim()}
    r_missing = _search(edges, dict(base_opts))
    r_undef = _search(edges, {**base_opts, "target": UNDEFINED})
    assert r_missing == r_undef and len(r_missing["paths"]) == 3

    with expect_query_error("GRAPH_INPUT"):
        _search(edges, {**base_opts, "target": None})

    # relationTypes=base.UNDEFINED 等价于未提供；relationTypes=None 抛 GRAPH_INPUT
    assert _search(edges, {**base_opts, "relationTypes": UNDEFINED}) == r_missing
    with expect_query_error("GRAPH_INPUT"):
        _search(edges, {**base_opts, "relationTypes": None})


def test_early_target_return_never_touches_later_invalid_edge_properties() -> None:
    touched: list[str] = []

    class GoodEdge(dict):
        def __getitem__(self, key):
            touched.append("edge0:" + key)
            return super().__getitem__(key)

    class ExplodingEdge:
        def __getattr__(self, name):
            touched.append("edge1:" + name)
            raise AssertionError(f"edge1 property {name} must not be read")

        def __getitem__(self, key):
            touched.append("edge1:" + key)
            raise AssertionError(f"edge1 item {key} must not be read")

    edges = [GoodEdge({"from": "A", "to": "B", "type": "r"}), ExplodingEdge()]
    res = _search(edges, {"start": "A", "target": "B", "direction": "OUT", "limits": _lim()})
    assert res["paths"] == [{"nodes": ["A", "B"], "edgeTypes": ["r"]}]
    assert res["complete"] is True and res["visited"] == 1
    assert touched == ["edge0:from", "edge0:to", "edge0:type"]


def test_edge_from_short_circuit_skips_to_and_type_reads() -> None:
    reads: list[str] = []

    class ShortCircuitEdge:
        def __getattr__(self, name):
            reads.append(name)
            if name == "from":
                return ""
            raise AssertionError(f"should not read {name}")

    with expect_query_error("GRAPH_EDGE"):
        _search([ShortCircuitEdge()], {"start": "A", "direction": "OUT", "limits": _lim()})
    assert reads == ["from"]


def test_graph_input_rejections_and_empty_early_returns() -> None:
    for opts in (
        None, False, 0, [],
        {"start": "", "direction": "OUT", "limits": _lim()},
        {"start": 1, "direction": "OUT", "limits": _lim()},
        {"start": "A", "direction": "SIDE", "limits": _lim()},
        {"start": "A", "direction": "OUT", "limits": None},
        {"start": "A", "direction": "OUT", "limits": 0},
        {"start": "A", "direction": "OUT", "limits": False},
    ):
        with expect_query_error("GRAPH_INPUT"):
            _search(CHAIN, opts)

    for bad_rt in (None, "r", [""], ["r", None], [1], [None]):
        with expect_query_error("GRAPH_INPUT"):
            _search(CHAIN, {"start": "A", "direction": "OUT", "relationTypes": bad_rt, "limits": _lim()})

    # 空边 / maxDepth=0 / 空 relationTypes 即使带坏边与零 maxReturned 也返回 complete（除 target===start 特例）
    bad_edges = [{"from": "", "to": None, "type": ""}]
    assert _search(bad_edges, {"start": "A", "direction": "OUT", "limits": _lim(max_depth=0, max_visited=0, max_returned=0)})["complete"] is True
    assert _search(bad_edges, {"start": "A", "direction": "OUT", "relationTypes": [], "limits": _lim(max_depth=2, max_visited=0, max_returned=0)})["complete"] is True
    assert _search([], {"start": "A", "direction": "OUT", "limits": _lim(max_returned=0)})["complete"] is True
