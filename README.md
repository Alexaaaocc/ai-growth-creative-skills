# Creator screening & social design

Two tools for reviewing creative work before it goes live. Both run locally with Python 3.9+ and the standard library.

达人筛选和审片，配合社媒海报、多语言轮播排版检查。示例中的编号、报价、播放量、评分和阈值均为模拟数据。

## 01　Who should make the next demo?

[Screen a shortlist](skills/creator-screening-and-audit/SKILL.md) · [Sample data](skills/creator-screening-and-audit/examples/creator_shortlist.csv) · [Review an 18-second cut](skills/creator-screening-and-audit/examples/script_cut_review_case.md)

The sample separates two decisions that often get mixed together. Would you commission a new video from this creator? Would you license a particular clip?

| Example | What changes the decision | Next step |
| --- | --- | --- |
| CREATOR-02 | Strong delivery and a close audience match, with a quote above the example budget | Negotiate the scope |
| CREATOR-04 | Audience data is missing | Request a redacted breakdown |
| CREATOR-05 | One clip reached 420,000 views. The organic median is 7,450. | Review that clip separately |

Run from the repository root. Adjust the example thresholds for your brief with the options listed by `--help`. A reviewer supplies the performance score. By default, fewer than five recent unboosted posts trigger a request for more data. Set `--min-organic-posts` to adjust the minimum.

```sh
python3 skills/creator-screening-and-audit/scripts/evaluate_creators.py \
  skills/creator-screening-and-audit/examples/creator_shortlist.csv
```

### How much does one hit change the decision?

The estimate caps one exceptional post at the second-highest organic count. The full hit still appears in clip review. The report shows how far the estimate moves when any one post is removed. A decision that crosses a relevant reach or strict budget cutoff goes to human review.

| Four posts with 10,000 views each, plus… | Previous estimate | Current estimate | Current action |
| --- | ---: | ---: | --- |
| One post at 85,000 | 25,000 | 10,000 | Review the clip separately |
| One post at 85,001 | 10,000 | 10,000 | Review the clip separately |

This example assumes strong on-camera delivery and the default sample rules. To replay historical reach, use one anonymized row per creator with matching view counts and paid flags in time order.

```sh
python3 skills/creator-screening-and-audit/scripts/evaluate_creators.py \
  skills/creator-screening-and-audit/examples/creator_shortlist.csv --backtest oldest-first
```

Treating the fictional sample as oldest first produces 35 next-post forecasts. Mean absolute error is 1,471.13 views for the capped mean, 1,468.33 for the previous rule and 1,472.86 for the median. The cap prevents the example reversal. Predictive performance needs evaluation on actual campaigns. See [how to interpret the report](skills/creator-screening-and-audit/SKILL.md#replay-history-when-ordered-data-are-available).

## 02　Will the copy fit on a phone?

[Read the layout rules](skills/social-carousel-layout/SKILL.md) · [Inspect the ten sample slides](skills/social-carousel-layout/examples/product_launch_carousel.json)

Check a carousel in English, German and Japanese at 4:5 and 9:16. The report flags missing translations, low contrast, overlapping text boxes, estimated text overflow and potential collisions with platform controls. Confirm line breaks in the final artwork.

```sh
python3 skills/social-carousel-layout/scripts/lint_carousel_spec.py \
  skills/social-carousel-layout/examples/product_launch_carousel.json --require-locales en,de,ja
```

## Reproduce the checks

```sh
python3 skills/creator-screening-and-audit/scripts/evaluate_creators.py --self-test
python3 -m unittest discover -s skills/creator-screening-and-audit/tests
python3 skills/social-carousel-layout/scripts/lint_carousel_spec.py --self-test
```

Use anonymous IDs in shared reports. Keep private rate cards, screenshots and working files outside the repository.
