# Nocturne FM — The Request Line

An always-on radio station that broadcasts from Karachi to an audience that may be asleep — and now
takes requests.

Amazon EventBridge wakes a producer Lambda every two hours. It reads the real sky over Karachi, writes
a show *and* the musical score to go under it in a single model call, synthesizes that score
sample-by-sample in pure Python, has Amazon Polly read the script, mixes the two, and publishes the
result to Amazon S3 — with nobody listening and nobody asking.

That was August. This weekend it learned to answer the phone.

**Live station:** https://5tf5wwlrfd3lu4cdsfpzalifxq0lulgl.lambda-url.us-east-1.on.aws/

---

## The one door

The August build was deliberately powerless from the outside. You could pin a word to the request
board, but nothing you did could put the station on air — only the schedule could, and keeping that
door shut was the whole point of an autonomous agent.

The showcase adds exactly one door, and keeps it narrow:

| | **Pin to board** | **Request live** |
|---|---|---|
| Who acts | the schedule | you |
| When it airs | next scheduled show, up to 2h | ~40 seconds |
| What you get | your word woven into the hour | a dedication of your own |
| Touches station memory | yes — feeds the self-critique loop | **no** |

A dedication borrows the microphone. It does not get a vote on how the station writes tomorrow.

## Architecture

```
   EventBridge  rate(2 hours)                    a listener, awake
        │                                               │
        │                                        POST /api/request
        │                                               │
        │                                     ┌─────────▼─────────┐
        │                                     │  StationFunction  │  256 MB · 15s
        │                                     │  the desk + line  │
        │                                     └─────────┬─────────┘
        │                                     throttle check (DynamoDB)
        │                                     async invoke ─┐
        │                                                   │
        └──────────────────►┌────────────────────────┐◄─────┘
                            │   BroadcastFunction    │  1769 MB · 300s
                            │  the producer          │
                            └────────────┬───────────┘
                                         │
        Open-Meteo ──► weather            │
        Gemini / Amazon Bedrock ──► script + score
        Amazon Polly ──► voice (PCM)      │
        pure-Python synth ──► music bed   │
        Amazon Comprehend ──► mood of its own writing
                                         │
                         ┌───────────────┴───────────────┐
                         ▼                               ▼
                 DynamoDB (state,               S3 (public episode
                  archive, requests,             audio, immutable)
                  throttle counters)
```

**AWS services:** Lambda · EventBridge · DynamoDB · S3 · Polly · Comprehend · SSM Parameter Store ·
CloudFormation (SAM transform) · IAM

## Why the request line is async

`StationFunction` is a 15-second web tier. A dedication takes 40–90 seconds to write, score, speak and
mix. So the request line does not render anything — it validates, rations, writes a request record,
and `invoke`s the producer with `InvocationType="Event"`. The browser then polls
`GET /api/request?id=…` and the page narrates the actual stage the station is in:

```
on the line  →  writing your dedication  →  scoring and speaking it  →  on air
```

## Rationing a public button

The request line is an unauthenticated endpoint that spends money and CPU every time it is pressed, so
it is capped twice — per listener and across the whole station — with two hourly counters in DynamoDB
that delete themselves via TTL:

```python
LIVE_PER_LISTENER = 3    # dedications one listener may request per hour
LIVE_PER_STATION  = 40   # what the whole station will cut per hour; the bill stops here
```

Rejection happens *before* anything is written, so a throttled caller costs one counter update.

## Run it

```bash
# rehearse the whole station on a laptop: in-memory DynamoDB, out/ instead of S3
python src/local.py

# deploy (no SAM CLI needed — the Serverless transform runs server-side)
aws cloudformation package --template-file template.yaml \
  --s3-bucket <your-artifacts-bucket> --output-template-file packaged.yaml
aws cloudformation deploy --template-file packaged.yaml --stack-name nocturne-live \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND
```

There are no third-party dependencies. The synthesizer, mixer, WAV writer and HTTP calls are stdlib
only, which is what lets the Lambda deploy be a plain zip with no build step, no layer and no
container.

### Writers

`LLM_PROVIDER` selects where the show gets written — `gemini`, `bedrock`, or `offline`. Amazon Bedrock
(Nova) is the intended home and the code path is live, but this account is under an account-level
Bedrock restriction, so the station currently runs on Gemini. Flipping the parameter needs no code
change. If every provider is dark it falls through to a seeded offline writer, because an agent that
throws at 3 a.m. is not an agent.

## Built for

The AWS Builder Center **Weekend Showcase Challenge**, the finale of the Summer Build Series.
Its predecessor — the always-on station without the phone — was the *Set your Creative App Free*
weekend.
