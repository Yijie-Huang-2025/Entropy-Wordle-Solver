import wordle
from math import log2


class wordle_solver:
    """
    Solve a Wordle puzzle using an entropy-based strategy with a few lightweight heuristics.

    The solver maintains a set of remaining candidate answers and chooses guesses to
    maximize expected information gain.
    """

    # Emoji characters used in guess feedback
    GREEN = "\U0001f7e9"
    YELLOW = "\U0001f7e8"
    GRAY = "\u2b1c"

    # Parameters used to balance speed and performance
    # ================================================================
    # SCORING_SCOPE_NUM_CANDIDATES_CUTOFF and SCORING_SCOPE_NUM_TRIES_CUTOFF:
    # Determine which words are scored when selecting the next guess.
    # See the method `update_next_guess_scores` for details.
    # ================================================================
    # DIRECT_GUESS_NUM_CANDIDATES_CUTOFF:
    # Determine when the solver will guess directly from the candidate list.
    # See the method `best_next_guess` for details.
    SCORING_SCOPE_NUM_CANDIDATES_CUTOFF = 80
    SCORING_SCOPE_NUM_TRIES_CUTOFF = 2
    DIRECT_GUESS_NUM_CANDIDATES_CUTOFF = 2

    # Heuristic weighting parameters
    # See the write-up and the method `next_guess_score` for details.
    ALPHA = 0.4
    BETA = 0.2
    GAMMA = 2.0

    # Load the word list once and reuse this list to avoid repeated disk reads,
    # thereby reducing overall runtime.
    WORDS = list(wordle.words)

    def __init__(self, p: wordle.puzzle, word_list: list[str] | None = None):
        """
        Initialize the solver for a given Wordle puzzle,
        along with a reference to the complete word list.

        Arguments
        ---------
        p:
            The `wordle.puzzle` instance to solve.
        word_list (optional):
            Specify an alternative (reference to the) full word list.
            If set to `None`, the solver loads the default word list `wordle_solver.WORDS`.
            Note:
                Pass in a *copy* of the original word list
                (e.g., `word_list=list(wordle.words)`).
                Otherwise, the solver would modify the original word list.
                When solving multiple puzzles, it's the best practice to
                create this copy before solving these puzzles,
                thereby avoiding repeated reads from disk and
                reducing the time required to solve each puzzle.

        Attributes of a wordle_solver object
        ------------------------------------
        self.
            p:
                The `wordle.puzzle` instance to solve.
            correct_letters:
                Mapping from position (0–4) to the confirmed letter at that position,
                or an empty string if unknown.
            words_next_guess_scores:
                Cached list of `(word, (score, num_patterns))` tuples
                for choosing the next guess.
            candidates:
                Current list of possible answers consistent with all feedback seen so far.
            word_list:
                A reference to the full word list.
        """
        self.p = p
        self.correct_letters: list[str] = [""] * 5
        self.words_next_guess_scores: list[tuple[str, tuple[float, int]]] = []
        self.candidates: list[str] = []
        self.word_list: list[str] = []
        if word_list is None:
            self.word_list = wordle_solver.WORDS
        else:
            self.word_list = word_list
        self.candidates = list(self.word_list)

    @staticmethod
    def encode_base3(code_wide: tuple[int]) -> int:
        """
        Convert a base-3 number represented as a tuple of digits into a base-10 integer.
        Returns -1 if any digit is not in {0, 1, 2}.
        Used for encoding guess feedback.
        `functools.lru_cache` is used to accelerate computations.
        """
        if not all(x in (0, 1, 2) for x in code_wide):
            return -1

        code_short = 0
        for i in range(len(code_wide)):
            code_short += code_wide[i] * (3**i)
        return code_short

    @staticmethod
    def encode_guess_pattern(guess: str, answer: str) -> int:
        """
        Simulate Wordle-style feedback for a guess against a given answer and encode it.

        The feedback is encoded as a base-3 number with five digits (one per position):
        2 = green (correct letter, correct position),
        1 = yellow (correct letter, wrong position),
        0 = gray (letter not present, or already accounted for).

        The base-3 digits are then converted to a single base-10 integer,
        yielding a compact representation of the feedback.

        Returns -1 for invalid inputs (non-5-letter words or length mismatch).

        `functools.lru_cache` is used to accelerate computations.
        """
        if len(guess) != len(answer) or len(guess) != 5:
            return -1

        code_wide = [0, 0, 0, 0, 0]

        # `remaining_letter_count` tracks how many occurrences of each letter in the
        # answer remain available to be marked as yellow after green matches are assigned.
        # This is necessary to correctly handle duplicate letters: once all occurrences
        # of a letter in the answer have been accounted for, additional occurrences of
        # that letter in the guess must be marked gray rather than yellow.
        remaining_letter_count: list[int] = [0] * 26

        # First pass: assign green tiles and count remaining unmatched letters in the answer.
        for i in range(5):
            if guess[i] == answer[i]:
                code_wide[i] = 2
            else:
                remaining_letter_count[ord(answer[i]) - ord("a")] += 1

        # Second pass: assign yellow tiles where available letter counts remain.
        for i in range(5):
            if code_wide[i] == 2:
                continue
            cur_letter = guess[i]
            if remaining_letter_count[ord(cur_letter) - ord("a")] > 0:
                code_wide[i] = 1
                remaining_letter_count[ord(cur_letter) - ord("a")] -= 1

        return wordle_solver.encode_base3(code_wide=tuple(code_wide))

    @staticmethod
    def encode_result_pattern(result: tuple[str]) -> int:
        """
        Encode an observed feedback pattern into an integer.

        The pattern is treated as a 5-digit base-3 number:
        2 = green, 1 = yellow, 0 = gray.

        The base-3 digits are then converted to a single base-10 integer,
        yielding a compact representation of the feedback pattern.

        Returns -1 if the pattern does not have length 5.

        `functools.lru_cache` is used to accelerate computations.
        """
        if len(result) != 5:
            return -1
        code_wide = [0, 0, 0, 0, 0]
        for i in range(5):
            match result[i]:
                case wordle_solver.GREEN:
                    code_wide[i] = 2
                case wordle_solver.YELLOW:
                    code_wide[i] = 1

        return wordle_solver.encode_base3(code_wide=tuple(code_wide))

    @staticmethod
    def entropy_word_possible_feedbacks(occurrence_dict: dict[int, int]) -> float:
        """
        Compute the information entropy of a candidate word as the next guess,
        based on all possible feedback patterns for this guess
        (the keys in `occurrence_dict`, each encoded as a base-10 number)
        and the number of possible answers that produce each feedback pattern
        (the values in `occurrence_dict`).
        """
        frequency_sum = sum(occurrence_dict.values())
        entropy = 0.0
        for freq in occurrence_dict.values():
            entropy += -freq / frequency_sum * log2(freq / frequency_sum)
        return entropy

    def next_guess_score(self, word: str) -> tuple[float, int]:
        """
        Score a word as the next guess.

        The score is based on information gain with small penalties to prefer balanced
        partitions and a small bonus for guessing a remaining candidate:

            score = entropy
                    - ALPHA * (max_bucket / n)
                    - BETA  * (E[size] / n)
                    + GAMMA * (1[word in candidates] / n)

        where `n` is the current number of candidates, `max_bucket` is the largest
        feedback bucket size, and `E[size]` is the expected bucket size under
        the feedback distribution.

        Returns
        -------
        (float, int)
            (score, number_of_distinct_feedback_patterns).
        """
        # `occurrence_dict`:
        # Mapping from an encoded feedback pattern to the number of candidate answers
        # that would yield that pattern.
        occurrence_dict: dict[int, int] = {}
        for secret in self.candidates:
            code = wordle_solver.encode_guess_pattern(guess=word, answer=secret)
            occurrence_dict[code] = occurrence_dict.get(code, 0) + 1
        entropy = wordle_solver.entropy_word_possible_feedbacks(
            occurrence_dict=occurrence_dict
        )
        sizes = list(occurrence_dict.values())
        max_bucket = max(sizes)
        n = len(self.candidates)
        E_sizes = sum([i**2 for i in sizes]) / n
        score = (
            entropy
            - wordle_solver.ALPHA * max_bucket / n
            - wordle_solver.BETA * E_sizes / n
            + wordle_solver.GAMMA * int(word in self.candidates) / n
        )
        return score, len(occurrence_dict)

    def update_next_guess_scores(self):
        """
        Compute and cache scores used to choose the next guess.

        To balance speed and performance:
        - If the candidate set is small or there are few guesses remaining,
          score the full word list (`wordle.words`) to allow exploratory "probe" guesses
          that may reduce the candidate set faster.
        - Otherwise, score only the current candidates for efficiency.

        The thresholds determining what constitutes a small candidate set and “few” remaining guesses
        are controlled by `SCORING_SCOPE_NUM_CANDIDATES_CUTOFF` and `SCORING_SCOPE_NUM_TRIES_CUTOFF`.

        The cached list `self.words_next_guess_scores` is sorted by:
        (1) descending score,
        (2) descending number of patterns,
        (3) alphabetical order of the word.
        """
        pool = []
        if (
            len(self.candidates) <= wordle_solver.SCORING_SCOPE_NUM_CANDIDATES_CUTOFF
            or 6 - self.p.n_guesses() <= wordle_solver.SCORING_SCOPE_NUM_TRIES_CUTOFF
        ):
            pool = self.word_list
        else:
            pool = self.candidates
        self.words_next_guess_scores = [
            (w, self.next_guess_score(word=w)) for w in pool
        ]
        self.words_next_guess_scores.sort(key=lambda x: (-x[1][0], -x[1][1], x[0]))

    def best_next_guess(self) -> str:
        """
        Return the next guess to play.

        If very few candidates remain, directly guess from the candidate list.
        Otherwise, compute scores and pick the highest-scoring word.

        The threshold determining what constitutes "very few candidates"
        is controlled by `DIRECT_GUESS_NUM_CANDIDATES_CUTOFF`.
        """
        if len(self.candidates) <= wordle_solver.DIRECT_GUESS_NUM_CANDIDATES_CUTOFF:
            return self.candidates[0]
        else:
            self.update_next_guess_scores()
            return self.words_next_guess_scores[0][0]

    def update_correct_letters(self, guess: str, result: list[str]):
        """
        Update letters that are confirmed to be correct and in the correct position.
        """
        for i in range(5):
            if result[i] == wordle_solver.GREEN:
                self.correct_letters[i] = guess[i]

    def update_candidates(self, last_guess: str, last_result: list[str]):
        """
        Update the candidate answer list using the feedback from the most recent guess.

        A word remains a candidate if simulating its feedback against `last_guess`
        matches the observed feedback `last_result`.
        """
        self.candidates = [
            s
            for s in self.candidates
            if wordle_solver.encode_guess_pattern(guess=last_guess, answer=s)
            == wordle_solver.encode_result_pattern(result=tuple(last_result))
        ]

    def manual_guess(self, manual_guess: str):
        """
        Play a guess provided by the user,
        then summarize and update the information obtained from the feedback.
        """
        if self.p.n_guesses() >= 6 or self.p.is_solved() or self.p.revealed:
            return
        result = self.p.guess(manual_guess)
        self.update_correct_letters(guess=manual_guess, result=result)
        self.update_candidates(last_guess=manual_guess, last_result=result)

    def auto_guess(self, initial_guess: str | None = None) -> wordle.puzzle:
        """
        Solve the puzzle automatically by repeatedly choosing the best next guess.

        If `initial_guess` is provided, it is played first;
        otherwise the solver starts from the current puzzle state.
        """
        if initial_guess is not None:
            self.manual_guess(manual_guess=initial_guess)
        while (
            self.p.n_guesses() < 6
            and len(self.candidates) > 0
            and (not self.p.is_solved())
            and (not self.p.revealed)
        ):
            if len(self.candidates) == 1:
                self.p.guess(self.candidates[0])
            elif all(self.correct_letters):
                self.p.guess("".join(self.correct_letters))
            else:
                self.manual_guess(manual_guess=self.best_next_guess())
        return self.p


def puzzle_solver(p: wordle.puzzle) -> wordle.puzzle:
    """
    Create a wordle_solver object and solve the Wordle puzzle within this solver.

    See the write-up for details on our choice of the first guess.
    """
    solver = wordle_solver(p=p)
    solver.auto_guess(initial_guess="lants")
    return p