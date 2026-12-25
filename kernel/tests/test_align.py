import numpy as np

from kernel.engine.align import make_same_length

SHORT = np.array([[0.0, 1.0], [3.0, 4.0]])
LONG = np.array([[0.0, 1.0, 5.0], [6.0, 7.0, 8.0]])
SHORT_HELD = np.array([[0.0, 1.0, 5.0], [3.0, 4.0, 4.0]])


def test_make_same_length_holds_a_shorter_true_run_at_its_last_values():
    true_data, user_data = make_same_length(SHORT, LONG)
    np.testing.assert_array_equal(true_data, SHORT_HELD)
    np.testing.assert_array_equal(user_data, LONG)


def test_make_same_length_holds_a_shorter_player_run_at_its_last_values():
    true_data, user_data = make_same_length(LONG, SHORT)
    np.testing.assert_array_equal(true_data, LONG)
    np.testing.assert_array_equal(user_data, SHORT_HELD)


def test_make_same_length_leaves_equal_lengths_alone():
    true_data, user_data = make_same_length(LONG, LONG + 1)
    np.testing.assert_array_equal(true_data, LONG)
    np.testing.assert_array_equal(user_data, LONG + 1)
