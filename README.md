# Entropy-based Wordle Solver

Developed by [Steven Chen](https://www.sttlchen.com/) and Yijie Huang, based on skeleton code for a Python implementation of Wordle provided by Professor Colin Rundel at Duke University.

## What is Wordle?

Wordle is a word puzzle where you get six tries to guess a five-letter word. Try the official game on [The New York Times Wordle website](https://www.nytimes.com/games/wordle/index.html).

<img src="intro.png" width="350" alt="Image description">

## How to play Wordle in Python

Professor Colin Rundel developed a Python script (`wordle.py`) that implements the Wordle game. Unlike the original Wordle, which selected answers from a curated list of 2,315 words (later reduced to 2,309 by The New York Times), this implementation considers all 12,972 words accepted as valid guesses in the original Wordle dictionary (provided in `wordlist.txt`) as possible answers.

1. [Install uv](https://docs.astral.sh/uv/getting-started/installation/), a Python package and project manager.
2. Set up the virtual environment and install the required dependencies by running the following command in the project directory:
```bash
uv sync
```
3. Start a Python session using the project's virtual environment:
```bash
uv run python
```
- Alternatively, you can run the scripts using your locally installed Python interpreter. Python 3.10 or later is required, although we recommend Python 3.11 or newer. Please note that the scripts have only been tested with Python 3.14.
4. Import the Wordle module in the Python session:
```python
import wordle
```
5. Create a Wordle puzzle. You can optionally specify a random seed for reproducibility:
```python
p = wordle.puzzle(seed=123)
```
6. Play the game by submitting five-letter guesses using the `guess()` method. Each guess returns feedback indicating which letters are correct.
``` python
p.guess("acute")
```

    ['🟨', '⬜', '⬜', '⬜', '⬜']

``` python
p.guess("lairs")
```

    ['⬜', '🟩', '🟨', '⬜', '🟨']

``` python
p.guess("basin")
```

    ['🟩', '🟩', '🟩', '🟩', '⬜']

``` python
p.guess("basij")
```

    ['🟩', '🟩', '🟩', '🟩', '🟩']

- The feedback follows the standard Wordle rules:

    - Green: The letter is correct and in the correct position.

    - Yellow: The letter appears in the target word but is in the wrong position.

    - Gray: The letter does not appear in the target word, or all occurrences of that letter have already been accounted for.

7. Inspect the puzzle and its status. To display the complete guessing history, evaluate the puzzle object:

``` python
p
```

    Wordle puzzle: (Solved)
    1. 🟨 ⬜ ⬜ ⬜ ⬜ (acute)
    2. ⬜ 🟩 🟨 ⬜ 🟨 (lairs)
    3. 🟩 🟩 🟩 🟩 ⬜ (basin)
    4. 🟩 🟩 🟩 🟩 🟩 (basij)

- To check whether the puzzle has been solved:

``` python
p.is_solved()
```

    True
- To retrieve the number of guesses made:
``` python
p.n_guesses()
```

    4

## How to use our solver

1. Set up the environment and start a Python session by following Steps 1–3 in the previous section.
2. Import the Wordle game and solver modules:
```python
import wordle
import solver
```
3. Create a Wordle puzzle and run the solver:
```python
p = wordle.puzzle(seed=123)
solver.puzzle_solver(p)
```
4. Check the results.
```python
p.is_solved()
p
p.n_guesses()
```

## Implementation

Our implementation of the Wordle solver is inspired by the following sources:

-   3Blue1Brown’s YouTube video: [Solving Wordle using information theory](https://www.youtube.com/watch?v=v68zYyaEmEA)
-   ACME Labs: [Information Theory and Wordle](https://labs.acme.byu.edu/Volume3/InformationTheory/InformationTheory.html)
-   ChatGPT 5.2

We implement a class `wordle_solver` that encapsulates the logic for solving a Wordle puzzle. Each time the function `puzzle_solver` is called, it creates a `wordle_solver` object and solves the given `wordle.puzzle` instance within this solver.

A `wordle_solver` object maintains four key attributes:

-   `p`: the `wordle.puzzle` instance to be solved.
-   `correct_letters`: a dictionary mapping positions (0–4) to confirmed letters, or an empty string if unknown.
-   `words_next_guess_scores`: a cached structure storing scores of candidate guesses, used to select the next guess.
-   `candidates`: the current set of possible answers consistent with all feedback observed so far.

After each guess, the solver collects the feedback returned by the puzzle, then updates `correct_letters`, `words_next_guess_scores`, and `candidates` accordingly. It then selects the next guess based on the updated scores and repeats this process until the puzzle is solved or the six-guess limit is reached.

### Scoring Algorithm for Guess Selection

#### Feedback Partition

At each step of the Wordle solver, the algorithm maintains a set $S$ of possible secret words consistent with all feedback observed so far (which is `self.words_next_guess_scores`). For a possible guess $g$, the solver simulates its feedback pattern against every possible secret $w \in S$. Each feedback pattern corresponds to a bucket

```math
S_p(g) = \left\{ w \in S : \text{pattern}(g,w) = p \right\},
```

so the guess $g$ partitions the candidate set $S$ into disjoint subsets ${S_p(g)}$.

Let $N = \left|S\right|$, $s_p(g) = \left|S_p(g)\right|$.

#### Entropy (Information Gain)

The information gained from guess $g$ is measured by the entropy of the induced partition:

```math
H(g) = -\sum_{p} \frac{s_p(g)}{N} \log_2\left(\frac{s_p(g)}{N}\right).
```

A higher entropy indicates that the guess is expected to provide more information on average.

#### Expected Remaining Candidates

To better align the objective with minimizing total guesses, the solver also computes the expected number of remaining candidates after playing $g$:

```math
E_{\text{size}}(g)
= \sum_p \frac{s_p(g)}{N} \cdot s_p(g)
= \frac{1}{N} \sum_p (s_p(g))^2 .
```

This penalizes guesses that leave large surviving buckets.

#### Worst-Case Remaining Candidates

Since Wordle enforces a strict six-guess limit, worst-case behavior matters. The solver therefore computes:

```math
\text{max\_bucket}(g) = \max_p s_p(g),
```

which represents the largest possible candidate set remaining after the guess.

#### Hybrid Scoring Rule

The final score used to rank guesses combines these criteria:

```math
\text{Score}(g) = H(g)-\alpha \frac{\text{max\_bucket}(g)}{N}-\beta \frac{E_{\text{size}}(g)}{N}+\gamma \frac{\mathbf{1}{\{g \in S\}}}{N},
```

where:

-   $\alpha$ controls avoidance of risky worst-case splits,
-   $\beta$ penalizes large expected remaining sets,
-   $\gamma$ slightly favors guesses that are themselves valid candidate answers ($\mathbf{1}\{\cdot\}$ is the indicator function).

The guess with the highest score is selected as the next move.

#### Stage-Dependent Strategy

In early stages (large $N$), entropy dominates and the solver prioritizes exploratory guesses. In late stages (small $N$), the penalty terms become more influential, encouraging direct candidate guesses and preventing wasted probe moves.

This hybrid entropy-based scoring balances information gain, worst-case safety, and finishing efficiency, producing strong performance within the six-guess constraint.

#### Balancing Speed and Performance

In principle, selecting the next guess would require scoring all 12,972 words in `wordle.words`. However, doing so at every step is computationally expensive and unnecessary in practice. Instead, we adaptively restrict the scoring scope. In early stages, when the number of remaining candidates $N$ is large and several guesses remain, we score only words in `self.candidates`. In late stages, when $N$ is small or few guesses remain, we expand the scoring scope to include all words in `wordle.words` to allow informative probe guesses.

The thresholds determining what constitutes a “large” $N$ and “few” remaining guesses are controlled by `SCORING_SCOPE_NUM_CANDIDATES_CUTOFF` and `SCORING_SCOPE_NUM_TRIES_CUTOFF`.

Additionally, we provide a user-adjustable parameter `DIRECT_GUESS_NUM_CANDIDATES_CUTOFF`, which specifies when the solver switches to directly guessing from the candidate list (i.e., when `len(self.candidates) <= DIRECT_GUESS_NUM_CANDIDATES_CUTOFF`). This prevents wasted probe guesses in the endgame and improves finishing efficiency.

Finally, the solver loads the word list once (`WORDS = list(wordle.words)`) and reuses this list to avoid repeated disk reads, thereby reducing overall runtime. Users may also specify an alternative full word list via the optional `word_list` argument when instantiating the solver, providing flexibility in defining the scope of valid guesses.

### Feedback Pattern Encoding

Each feedback pattern is encoded as a single integer for efficient comparison. The five feedback tiles are mapped to ternary digits: gray $\mapsto 0$, yellow $\mapsto 1$, and green $\mapsto 2$. Interpreting these digits as a base-3 number yields a unique code in the range $0$ to $3^{5}-1=242$. This compact representation enables efficient comparison between observed and simulated feedback patterns and allows candidate sets to be partitioned using simple integer equality checks rather than string or list comparisons.

### The Best Opening Guess

For the first guess, we use the word *"salet"*, which is widely recommended by online analyses (e.g., [3Blue1Brown’s follow-up analysis on optimal Wordle openers](https://www.youtube.com/watch?v=fRed0Xmc2Wg) and [Jonathan Olson’s post](https://jonathanolson.net/experiments/optimal-wordle-solutions#results)) as one of the strongest opening guesses for the NYTimes Wordle. Although the optimal opener for our solver could in principle be computed using the `auto_guess` method of the `wordle_solver` class (by setting `initial_guess=None`), doing so would be computationally expensive and unnecessarily slow. Therefore, even though the Wordle variant in this assignment differs from the NYTimes version in that any of the 12,927 words may serve as the hidden answer, we adopt this empirically validated opener from the standard Wordle setting.

## Evaluation

Our code achieved an accuracy rate above 99% with approximately 4.15 guesses on average. 

According to [this article](https://www.poirrier.ca/notes/wordle-optimal/), when the secret word can be any of the 12,972 valid Wordle guess words, a strategy has been found that guarantees a solution within six guesses while requiring only approximately 4.07771 guesses on average. Although this strategy is believed to be optimal, its global optimality in terms of the average number of guesses has not been formally established. The strategy was obtained through extensive computational search over decision trees. In contrast, our solver uses an information-entropy-based heuristic to select guesses, offering a more flexible approach that can be readily adapted to different word lists.

You can evaluate the performance of our solver by running the following code (provided by Professor Rundel):
```python
import wordle
import solver
import random


random.seed(123)    # Pick a random seed here
n = 500             # Adjust the number of puzzles here. Note that solving a large number of puzzles may take considerable time.

puzzles  = [wordle.puzzle() for i in range(n)]
attempts = [solver.puzzle_solver(p) for p in puzzles]
solved   = [p for p in puzzles if p.is_solved()]
n_guess  = [p.n_guesses() for p in solved]

print(f"Solved {len(solved)} of {len(puzzles)} puzzles attempted.")
if (len(solved) != 0):
    print(
        f"Average # of guesses required: {sum(n_guess)/len(n_guess)}"
    )
```



