# A deployment review with two reports

A team must decide whether to move a model into production. A lower error might come with higher latency, and neither metric tells us whether the model has been tested under realistic conditions.

## Reproduce the source check

From the repository root after installing the dependencies, run

```sh
python review_documents.py samples/report-a.md samples/report-b.md --question "inference latency"
```

Inspect the `workflow`, `model_requests` and `answer.claims` fields. The path is `retrieve → validate` with zero model calls. Each excerpt references its original indexed passage. Change the query to “satellite latency” and check for `no_matches`. The search does not treat “latency” alone as sufficient for that query.

## Compare the evidence

In the web demo, choose **Try the example reports** and use this question with Gemini after reviewing the consent notice.

> Which model has lower error, what is the latency tradeoff, and what would you still need to know before deploying it? Separate reported results from recommendations.

Check the response against these fictional report values.

| Evidence | [Report A](../samples/report-a.md) | [Report B](../samples/report-b.md) |
| --- | --- | --- |
| Mean absolute error | 2.4 metres | 1.8 metres |
| Latency per case | 12 ms | 20 ms |
| Tests under noise or sensor failure | None reported as performed | None reported as performed |
| Production deployment | Proposed only | None |

A good review distinguishes the six-tenths of a metre reduction in error from the eight milliseconds of added latency. The acceptable latency threshold is unspecified. A suggestion to test sensor failures should be identifiable as a recommendation.

Open **Review activity**. Planning expands the query, retrieval gathers passages, and the model decides whether to request another search or page. The tool node only runs when needed. The checking node uses the same model to inspect the draft. Validation resolves the supplied IDs locally. An unknown ID in a final answer causes rejection even if the prose sounds convincing.

## Exercise a tool loop without an API key

```sh
python review_documents.py --provider walkthrough
```

This uses scripted decisions with real retrieval and citation resolution. Expect `decide → tool → decide → tool → decide → validate`. The model request count is zero. This demonstrates routing and provenance only. To inspect a failure, see the unseen citation, invalid page and request budget tests in [test_agent.py](../tests/test_agent.py).
