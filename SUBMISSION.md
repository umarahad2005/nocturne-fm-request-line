# Submission pack — copy/paste into AWS Builder Center

Everything below is ready to paste. Publish **before Aug 31, 1:00 PM PT / 20:00 UTC**.

---

## 1. Title

```
Weekend Showcase Challenge: Nocturne FM — The Request Line
```

## 2. Description / subtitle

This is the one-line summary that shows under the title and on article cards.

```
An always-on radio station that broadcasts to an empty room every two hours — and now cuts you a personal dedication in about forty seconds if you ask it to. Built on AWS Lambda, EventBridge, Polly, DynamoDB and S3.
```

## 3. Tags

```
application
challenge
```

`#application` is the one the rules require. `#challenge` matches what the other entries used.

## 4. Body

Paste the full contents of `ARTICLE.md` (1,512 words — the minimum is 500).

## 5. Cover image

Optional, but the entries that stand out have one. Take a screenshot of the live station —
the dark player with the amber waveform reads well as a card image.

---

## 6. Comment to post on the challenge article

Post this on **[Weekend Challenge: Builder Showcase!](https://builder.aws.com/content/3HkNb1MMYSxakNKMXge0e67kxbo/weekend-challenge-builder-showcase)**
*after* you publish, so you can fill in your own article link.

> **Replace `<YOUR ARTICLE URL>` with the published URL before posting.**

```
Weekend Showcase Challenge entry, Nocturne FM — The Request Line 📻

An always-on radio station that broadcasts from Karachi to an audience that may be asleep. Amazon EventBridge wakes a Lambda every two hours; it reads the real weather, writes a show and its musical score in one call, synthesizes the music sample-by-sample in pure Python, and Amazon Polly reads it — with nobody listening.

This weekend it learned to answer the phone. You can leave a word, dedicate it to someone, and the station cuts you a live dedication in about forty seconds — while the scheduled broadcast carries on untouched. Two independent triggers, one producer, rationed in DynamoDB so a public button can't run up a bill.

Article: <YOUR ARTICLE URL>
Live station: https://5tf5wwlrfd3lu4cdsfpzalifxq0lulgl.lambda-url.us-east-1.on.aws/
GitHub: https://github.com/umarahad2005/nocturne-fm-request-line

Built using AWS Lambda, Amazon EventBridge, Amazon DynamoDB, Amazon S3, Amazon Polly, Amazon Comprehend and AWS Systems Manager Parameter Store.

Big thanks to @Lewis Sawe — The Museum That Grows is what convinced me an agent's archive is the real artifact, not any single output. The station cut a dedication to you while I was testing this. 🎙️

Thank you @Ben Fowler and the Builder Center team for running the Summer Build Series! #application
```

---

## Links used in the submission

| What | URL |
|---|---|
| Live station | https://5tf5wwlrfd3lu4cdsfpzalifxq0lulgl.lambda-url.us-east-1.on.aws/ |
| GitHub repo | https://github.com/umarahad2005/nocturne-fm-request-line |
| August build (still live) | https://7b45sgq6b4a3al66jomango2740zzvgk.lambda-url.us-east-1.on.aws/ |

## One thing to check before publishing

The "What I learned across the summer" section says my first AWS build was **ReceiptRadar** in
June/July. I took that from the `receiptradar` stack in the account (created July 31). If that is not
actually your Summer Build Series entry, edit that paragraph — everything else in the article is
verified against the deployed system.
