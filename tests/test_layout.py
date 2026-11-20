from swarm.layout import FIVE, GEO, GOOD, GROUPS, LIFE, WIDTH


def test_life_is_one_row_of_columns():
    assert list(LIFE) == ["trying", "in", "pissed", "gone"]
    ys = {LIFE[k][1] for k in LIFE}
    assert len(ys) == 1
    assert LIFE["gone"][2] < WIDTH * 0.5


def test_stage_group_is_life():
    assert GROUPS["stage"][2] == "Today"


def test_five_camps_are_one_row():
    for floor in (GEO, GOOD, FIVE):
        assert len(floor) == 5
        ys = {floor[k][1] for k in floor}
        assert len(ys) == 1
        widths = [floor[k][2] for k in floor]
        assert max(widths) - min(widths) < 0.01
        assert floor[list(floor)[-1]][2] < WIDTH * 0.3
