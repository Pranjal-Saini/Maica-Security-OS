---
title: Open-source repos to study
date: 2026-11-19
tags: [security-os, research, open-source]
---

# Open-source repos to study

## PII detection and masking
- **microsoft/presidio**: the core detection engine; includes presidio-image-redactor, which runs OCR before detecting PII.
- **StarPII** (bigcode-project) and **gretelai** NER models on Hugging Face: ML models trained to recognise PII.

## Data discovery scanners
- **ankane/pdscan**: scans Postgres, MySQL, MongoDB, S3 and files for personal data. Small and readable; start here.
- **ethyca/fides** and **fideslang**: privacy-engineering platform with data mapping and DSRs.
- **DataHub** (datahub-project/datahub) and **OpenMetadata**: data catalogs with automatic PII tagging.

## Extracting text from media
- **PaddleOCR** and **tesseract-ocr/tesseract**: OCR.
- **openai/whisper** and **SYSTRAN/faster-whisper**: speech-to-text.
- **FFmpeg**: video frames.
- **apache/tika**: text from documents.

## Real-time and scale
- **debezium/debezium** with **Apache Kafka**: streams database changes.
- **ray-project/ray**: distributed scanning.

## Suggested reading order
1. pdscan, to see a simple scanner end to end.
2. How Presidio adds custom recognizers (where Aadhaar and PAN checks go).
3. How Debezium feeds database changes into a pipeline.

Those three together are the skeleton of the product.

> [!WARNING]
> The StarPII and fideslang names were not confirmed as exact; check them when looking them up.

Related: [PII detection at scale](pii-detection-at-scale.md), [Layers and tech stack](../architecture/layers-and-tech-stack.md)
