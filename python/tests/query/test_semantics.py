def test_sparse_vector_coordinate_rejected():
    import pytest
    from dh_oracle.tagged import HOLE
    from domain_harness.query import QueryError, VectorQueryElement

    opts = {"metric": "L2", "dimension": 2, "topK": 2, "maxVisited": 10}
    with pytest.raises(QueryError, match="^DH_STD_QUERY_VECTOR_VALUE$"):
        VectorQueryElement().search(
            [{"id": "a", "vector": [1, HOLE]}], [1, 0], lambda _: True, opts
        )
