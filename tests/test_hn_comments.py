from benchmarks.hn.comments import count_comment_nodes, select_comments


def _c(cid, text, children=None, author="u"):
    return {"id": cid, "text": text, "author": author, "children": children or []}


def test_keeps_comment_with_a_reply():
    item = {"children": [_c(1, "short", [_c(2, "reply")])]}
    kept = select_comments(item)
    assert [c.comment_id for c in kept] == [1, 2]


def test_drops_short_childless_root():
    item = {"children": [_c(1, "nice")]}
    assert select_comments(item) == []


def test_keeps_long_childless_root():
    item = {"children": [_c(1, "x" * 500)]}
    kept = select_comments(item)
    assert [c.comment_id for c in kept] == [1]


def test_respects_max_depth():
    deep = _c(5, "deepest")
    for cid in (4, 3, 2, 1):
        deep = _c(cid, "level", [deep])
    kept = select_comments({"children": [deep]}, max_depth=2)
    assert [c.comment_id for c in kept] == [1, 2, 3]


def test_depth_first_order_keeps_reply_chains_adjacent():
    item = {"children": [
        _c(1, "a", [_c(2, "a-reply")]),
        _c(3, "b", [_c(4, "b-reply")]),
    ]}
    assert [c.comment_id for c in select_comments(item)] == [1, 2, 3, 4]


def test_records_depth_and_author():
    item = {"children": [_c(1, "root", [_c(2, "child", author="bob")])]}
    kept = select_comments(item)
    assert kept[0].depth == 0
    assert kept[1].depth == 1
    assert kept[1].author == "bob"


def test_skips_deleted_comments_without_text():
    item = {"children": [_c(1, None, [_c(2, "real reply")])]}
    kept = select_comments(item)
    assert [c.comment_id for c in kept] == [2]


def test_handles_story_with_no_comments():
    assert select_comments({"children": []}) == []
    assert select_comments({}) == []


def test_max_comments_caps_a_huge_thread():
    roots = [_c(i, "root", [_c(i + 1000, "reply")]) for i in range(1, 101)]
    assert len(select_comments({"children": roots}, max_comments=80)) == 80


def test_max_comments_zero_disables_the_cap():
    roots = [_c(i, "root", [_c(i + 1000, "reply")]) for i in range(1, 101)]
    assert len(select_comments({"children": roots}, max_comments=0)) == 200


def test_count_comment_nodes_counts_every_node_unfiltered():
    """count_comment_nodes must count every node actually in the tree,
    including ones select_comments would drop (short childless roots,
    deleted/no-text nodes) -- it is the denominator for what the emitter
    itself dropped, not what HN's API separately reports."""
    item = {"children": [
        _c(1, "root with a reply", [_c(2, "reply")]),
        _c(3, "short", []),          # filtered out by select_comments
        _c(4, None, [_c(5, "real")]),  # deleted node, still present
    ]}
    assert count_comment_nodes(item) == 5


def test_count_comment_nodes_empty_tree():
    assert count_comment_nodes({"children": []}) == 0
    assert count_comment_nodes({}) == 0
