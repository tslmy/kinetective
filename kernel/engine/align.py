"""
Utility functions for aligning and comparing datasets (e.g., true_data and user_data).
"""
import numpy as np


def make_same_length(
    true_data: np.ndarray, user_data: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """
    Give two runs the same length, by holding the shorter one at its last values.

    A run is cut off where its curves have settled, so its last values are what it
    stays at. Comparing only the part both have would hide the rest of the longer
    one: a mechanism that does nothing settles at once, and would be compared with
    the first moments of the real reaction only.

    Both have time in row 0, on the same time points as far as the shorter goes.
    """
    length = max(true_data.shape[1], user_data.shape[1])
    times = max(true_data, user_data, key=lambda data: data.shape[1])[0]

    def extend(data: np.ndarray) -> np.ndarray:
        missing = length - data.shape[1]
        if missing == 0:
            return data
        held = np.repeat(data[:, -1:], missing, axis=1)
        extended = np.concatenate([data, held], axis=1)
        extended[0] = times
        return extended

    return extend(true_data), extend(user_data)
