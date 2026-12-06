---
title: PII detection at scale
date: 2026-11-19
tags: [security-os, research, detection]
aliases: [Multimodal PII detection]
---

# PII detection at scale

Question (19 Nov 2026): why can't large companies find personal data inside a 1 TB pile of videos and PNGs, and what tech do discovery scanners use?

## Direction to research
**Content-aware sampling pipelines for multimodal PII detection.**

Classic scanners run regex and NER on text. Images and video contain no text until something extracts it (OCR, video keyframes, speech-to-text). Doing that on every byte costs too much, so real tools sample, run cheap filters first, and save heavy models for what is left.

## The staged pipeline
1. **Extract.** OCR images (PaddleOCR or Tesseract), sample video keyframes (FFmpeg), transcribe audio (Whisper).
2. **Detect.** Regex plus checksums first: Aadhaar has a Verhoeff checksum and PAN has a fixed format, so no trained model is needed for them. Then NER through Presidio, plus a document-layout classifier that recognises an Aadhaar or PAN card by its look. The "train a model on patterns" idea fits here.
3. **Scale.** Read files in chunks, sample, and run on distributed workers (Ray or Spark).

## Live databases
Search **Change Data Capture (CDC) with Debezium + Kafka**: it streams each insert or update from SQL or MongoDB into the same detection pipeline, so whole tables are not re-scanned.

Search terms: "multimodal PII detection pipeline", "Presidio image redactor", "Debezium CDC data classification".

> [!NOTE]
> In the plan, image, scanned PDF, audio and video detection is Phase 2 (GPU cost and tuning) and CDC is Phase 3, unless a pilot makes OCR a launch blocker.

Related: [Open-source repos to study](open-source-repos.md), [Scaling roadmap](../architecture/scaling-roadmap.md), [Customer interviews](2026-11-12-customer-interviews.md)
