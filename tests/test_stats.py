from poser.stats import binomial_p_value, summarize, wilson_interval


def test_wilson_interval_contains_the_rate():
    low, high = wilson_interval(8, 10)
    assert low < 0.8 < high
    assert 0 <= low < high <= 1


def test_empty_trial_has_no_interval():
    assert wilson_interval(0, 0) == (0.0, 0.0)


def test_balanced_coin_is_not_surprising():
    assert binomial_p_value(5, 10, 0.5) > 0.05


def test_all_successes_against_a_coin_flip_is_small():
    assert binomial_p_value(10, 10, 0.5) < 0.01


def test_summary_reports_the_rate_and_the_test():
    report = summarize(10, 10, 0.5)
    assert report["accuracy"] == 1
    assert report["p_value"] < 0.01
