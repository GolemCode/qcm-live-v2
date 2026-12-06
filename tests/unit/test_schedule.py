from live.schedule import current_slot


def test_groups_of_n_then_shorter_last_group():
    # 5 questions, groupes de 2, 10 s : créneaux [0,1] [0,1] [2,3] [2,3] [4]
    slots = [current_slot(5, 2, 10, t) for t in (0, 9.9, 10, 25, 39.9, 40, 49.9)]
    assert [(s.first, s.size, s.turn, s.end) for s in slots if s] == [
        (0, 2, 0, 10),
        (0, 2, 0, 10),
        (0, 2, 1, 20),
        (2, 2, 0, 30),
        (2, 2, 1, 40),
        (4, 1, 0, 50),
        (4, 1, 0, 50),
    ]
    assert current_slot(5, 2, 10, 50) is None


def test_rotation_gives_each_student_every_question_of_the_group():
    first, second = current_slot(6, 3, 5, 0), current_slot(6, 3, 5, 5)
    third = current_slot(6, 3, 5, 10)
    assert first and second and third
    for rank in range(7):
        seen = {s.question_for(rank) for s in (first, second, third)}
        assert seen == {0, 1, 2}
    assert len({first.question_for(r) for r in range(3)}) == 3


def test_before_start_is_first_slot():
    slot = current_slot(3, 1, 5, -2)
    assert slot and slot.first == 0 and slot.end == 5
