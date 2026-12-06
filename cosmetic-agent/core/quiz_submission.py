"""Storage-independent error for a reused quiz submission key."""


class QuizSubmissionConflict(ValueError):
    """The same submission key was used for different input."""
