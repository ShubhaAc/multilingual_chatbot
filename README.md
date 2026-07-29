# Multilingual Banking Support Chatbot — Laxmi Sunrise Bank

A **FastAPI + LangGraph backend** for multilingual banking support, combining general banking RAG with stateful, multimodal troubleshooting.

The system supports two major workflows:

1. **General Banking Q&A** (`/chat`) — multilingual RAG for FAQs, interest rates, branch information, service charges, banking hours, and other general banking information.
2. **Multimodal Multi-turn Troubleshooting** (`/support/chat`) — stateful troubleshooting where each turn can contain text, a screenshot, or both. Screenshot input is processed through OCR, and the extracted text is used as evidence by the turn classifier and resolution planner.

### Supported Languages

* English
* Romanized Nepali
* Devanagari Nepali

---

## Key Technical Highlights

* Multilingual RAG for banking information
* Multimodal troubleshooting with text and screenshot inputs
* Screenshot-only and text + screenshot turns
* OCR-assisted evidence extraction
* Stateful multi-turn resolution using Redis
* Hybrid issue classification using embedding similarity and RapidFuzz matching
* Reranking of issue-classification candidates
* Issue-specific troubleshooting step pools
* LLM-based structured resolution planning
* Deterministic guardrails around LLM decisions
* Human escalation for unresolved issues
* Opik observability
* Automated testing with Pytest

---

## Table of Contents

* [Overview](#overview)
* [Architecture](#architecture)
* [General Banking Q&A](#1-general-banking-qa-chat)
* [Multimodal Multi-turn Troubleshooting](#2-multimodal-multi-turn-troubleshooting-supportchat)
* [OCR Pipeline](#3-ocr-pipeline)
* [Project Structure](#project-structure)
* [Tech Stack](#tech-stack)
* [Prerequisites](#prerequisites)
* [Installation](#installation)
* [Environment Configuration](#environment-configuration)
* [Knowledge Base and Ingestion](#knowledge-base-and-ingestion)
* [Running the Application](#running-the-application)
* [API Endpoints](#api-endpoints)
* [Testing](#testing)
* [Manual Testing](#manual-testing)
* [Session Management](#session-management)
* [Resolution Planning](#resolution-planning)
* [Important Implementation Notes](#important-implementation-notes)
* [Debugging](#debugging)
* [Current Limitations](#current-limitations)
* [Quick Start](#quick-start)

---

# Overview

The chatbot separates **general banking information retrieval** from **stateful troubleshooting**.

```text
                         Multilingual Banking Chatbot
                                    │
                    ┌───────────────┴───────────────┐
                    │                               │
                    ▼                               ▼
             General Banking                  Troubleshooting
                  /chat                         /support/chat
                    │                               │
                    ▼                               ▼
               LangGraph                    Support Orchestrator
                    │                               │
                    ▼                               ▼
             ChromaDB Retrieval               Redis Session
                    │                               │
                    ▼                               ▼
             LLM Generation                Turn Classification
                                                    │
                                                    ▼
                                            Issue Classification
                                                    │
                                                    ▼
                                             Hybrid Matching
                                                    │
                                                    ▼
                                               Reranking
                                                    │
                                                    ▼
                                            Step Pool Lookup
                                                    │
                                                    ▼
                                            Resolution Planner
                                                    │
                                                    ▼
                                            Validation Rules
```

---

# Architecture

The application exposes two primary conversational workflows through FastAPI.

```text
                              ┌─────────────────────┐
                              │     FastAPI App     │
                              │       main.py       │
                              └──────────┬──────────┘
                                         │
                       ┌─────────────────┴──────────────────┐
                       │                                    │
                       ▼                                    ▼
                  POST /chat                         POST /support/chat
               General Banking Q&A                Multimodal Troubleshooting
                       │                                    │
                       ▼                                    ▼
                 ┌───────────┐                    ┌────────────────────┐
                 │ LangGraph │                    │ Support Orchestrator│
                 └─────┬─────┘                    └─────────┬──────────┘
                       │                                    │
         ┌─────────────┼─────────────┐                      │
         │             │             │                      │
         ▼             ▼             ▼                      ▼
      Intent       Language      ChromaDB                 Redis
      Detection    Detection     Retrieval               Session
         │             │             │                      │
         │             │       ┌─────┴─────┐                │
         │             │       │           │                ▼
         │             │      .get()    .query()     Turn Classification
         │             │       │           │                │
         │             │       └─────┬─────┘                ▼
         │             │             │               Issue Classification
         │             │             ▼                       │
         │             │       Merge by Score                ▼
         │             │             │                Hybrid Matching
         │             │             │                       │
         └─────────────┴──────┬──────┘                       ▼
                              ▼                         Reranking
                         Generation                         │
                                                          ▼
                                                    Step Pool Lookup
                                                          │
                                                          ▼
                                                   Resolution Planner
                                                          │
                                                          ▼
                                                   Validation Rules
```

---

# 1. General Banking Q&A (`/chat`)

The `/chat` endpoint handles **single-turn general banking questions**.

Examples include:

* Banking hours
* Branch information
* Interest rates
* Service charges
* General banking FAQs
* Other informational banking queries

## Processing Pipeline

```text
User Query
    │
    ▼
Intent Classification
    │
    ├── banking_hours
    │
    └── general_info
    │
    ▼
Language Detection
    │
    ├── en
    ├── ne_romanized
    └── ne_devanagari
    │
    ▼
ChromaDB Retrieval
    │
    ├── Structured fact lookup (.get)
    └── General text similarity search (.query)
    │
    ▼
Merge Results by Score
    │
    ▼
Retrieved Context
    │
    ▼
LLM Generation
    │
    ▼
Response in User's Language
```

The pipeline is implemented as a LangGraph workflow in:

```text
src/graph.py
```

## LangGraph Nodes

### `intent_node`

Routes the query into:

```text
banking_hours
general_info
```

### `language_node`

Detects:

```text
en
ne_romanized
ne_devanagari
```

### `retrieval_node`

Performs two ChromaDB retrieval paths:

1. **Structured fact lookup** using `.get()`
2. **General text similarity search** using `.query()`

The results are then merged and ordered by score.

The source data is located under:

```text
Data/General_Banking/
```

### `generation_node`

Generates the final answer in the detected language.

Prompt and language-format rules are maintained in:

```text
src/prompts/shared_schemas.py
```

These rules cover:

* Language style
* Date formatting
* Nepali lexicon guardrails
* Branch-name transliteration
* Response formatting

---

# 2. Multimodal Multi-turn Troubleshooting (`/support/chat`)

The `/support/chat` endpoint handles **stateful troubleshooting conversations**.

Unlike `/chat`, the troubleshooting flow maintains conversation state across multiple turns using Redis.

Each turn can contain:

* Text only
* Screenshot only
* Text + screenshot

A screenshot-only request is therefore a valid troubleshooting turn.

## Example Conversation

```text
Turn 1:
"mero transfer fail bhayo"

Turn 2:
[User attaches screenshot]

Turn 3:
"still kaam garena"
```

The system maintains the troubleshooting state across these turns.

---

## Troubleshooting Pipeline

```text
                         User Turn
                            │
                ┌───────────┴───────────┐
                │                       │
              Text                  Screenshot
                │                       │
                │                       ▼
                │                      OCR
                │                       │
                └───────────┬───────────┘
                            ▼
                        OCR_TEXT
                            │
                            ▼
                   Turn Classification
                            │
                ┌───────────┼────────────┐
                │           │            │
             Continue     Resolved     New Issue
                │                        │
                │                        ▼
                │                 Issue Classification
                │                        │
                │                        ▼
                │                  Hybrid Matching
                │                        │
                │             ┌──────────┴──────────┐
                │             │                     │
                │       Embedding Similarity    RapidFuzz
                │             │                     │
                │             └──────────┬──────────┘
                │                        ▼
                │                    Reranking
                │                        │
                │                        ▼
                │                    issue_class
                │                        │
                │                        ▼
                │                 Step Pool Lookup
                │                        │
                └────────────┬───────────┘
                             ▼
                    Resolution Planner
                             │
                             ▼
                    Deterministic Rules
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
           Continue       Resolved       Escalate
```

---

## Step 1 — Turn Classification

Implemented in:

```text
src/nodes/turn_classification_node.py
```

The classifier determines whether the current turn:

* Continues the existing issue
* Indicates that the issue has been resolved
* Introduces a new issue

The classifier can use both the user's message and OCR evidence.

---

## Step 2 — Issue Classification

When a new issue is detected, the system determines the relevant `issue_class` using a combination of:

* Embedding similarity
* RapidFuzz fuzzy matching
* Candidate reranking

The relevant classification components include:

```text
src/services/hybrid_search.py
src/services/reranker.py
src/services/classification.py
```

The classification flow is:

```text
User / OCR Error Text
        │
        ▼
Embedding Similarity
        │
        ├──────────────┐
        │              │
        ▼              ▼
 Semantic Match    RapidFuzz Match
        │              │
        └───────┬──────┘
                ▼
         Candidate Matches
                │
                ▼
            Reranking
                │
                ▼
           issue_class
```

Once the `issue_class` is identified, the system retrieves the corresponding troubleshooting step pool from:

```text
Data/issue_resolution_steps.csv
```

through:

```text
src/services/issue_resolution_steps.py
```

### Why a Vector Store Is Not Used for Step Retrieval

The individual troubleshooting steps are **not semantically retrieved from a vector database**.

The system first determines the `issue_class` through hybrid matching and reranking. It then performs a direct lookup of the corresponding step pool.

```text
User / OCR Evidence
        │
        ▼
Issue Classification
        │
        ├── Embedding similarity
        ├── RapidFuzz matching
        └── Reranking
        │
        ▼
Known issue_class
        │
        ▼
Direct Step Pool Lookup
        │
        ▼
Troubleshooting Steps
```

The step data is loaded once and cached in memory.

---

## Step 3 — Resolution Planning

Implemented in:

```text
src/nodes/resolution_turn_node.py
```

The resolution planner uses an LLM with structured output:

```text
ResolutionTurn
```

The planner chooses one of:

| Action     | Description                             |
| ---------- | --------------------------------------- |
| `advance`  | Provide the next troubleshooting step   |
| `repeat`   | Repeat a previous step when appropriate |
| `clarify`  | Ask for additional information          |
| `escalate` | Escalate to human support               |
| `resolved` | Mark the issue as resolved              |

---

## Step 4 — Deterministic Validation

The LLM's decision is not accepted blindly.

Deterministic rules validate the planner's output.

Examples include:

* Never unnecessarily resend a delivered step
* Never clarify twice consecutively
* Force escalation once `MAX_STEPS` is reached
* Prefer an untried, purpose-matched step when one exists
* Prevent invalid planner actions
* Protect against premature escalation

This provides a controlled boundary around LLM-based decision-making.

---

# 3. OCR Pipeline

Screenshots attached to `/support/chat` are processed through:

```text
src/services/ocr_pipeline.py
```

The OCR engine currently used is:

```text
PaddleOCR
```

## OCR Flow

```text
Screenshot
    │
    ▼
PaddleOCR
    │
    ▼
OCR_TEXT
    │
    ├───────────────────────┐
    ▼                       ▼
Turn Classifier       Issue Classification
                            │
                            ▼
                     Resolution Planner
```

The extracted `OCR_TEXT` can be used as evidence by the troubleshooting pipeline.

This allows the system to use information visible in a screenshot without requiring the user to manually type all of it.

---

# Project Structure

```text
Data/
  General_Banking/            # RAG source CSVs
                               # FAQs, rates, branches, charges, etc.
  issue_resolution_kb.csv     # Issue classification knowledge base
  issue_resolution_steps.csv  # Troubleshooting step pools

src/
  llm/
    clients.py                # LLM client factories

  models/
    schema.py                 # Pydantic request/response models

  nodes/                      # LangGraph + support-chat pipeline nodes

  prompts/                    # System prompts and shared schemas

  routes/                     # FastAPI routers
                              # /chat, /support/chat, /upload, ...

  services/
    classification.py         # Issue classification
    hybrid_search.py          # Embedding + fuzzy matching
    reranker.py               # Candidate reranking
    ocr_pipeline.py           # Screenshot OCR
    session_store.py          # Redis session management
    issue_resolution_steps.py # Troubleshooting step pools
    ...                       # Other application services

  graph.py                    # LangGraph wiring for /chat

ingestion/
  ingest.py                   # Builds ChromaDB vector store

main.py                       # FastAPI application entrypoint
config.py                     # Environment-driven configuration

tests/                        # Pytest test suite

support-chat-console.html     # Manual /support/chat test console
```

---

# Tech Stack

| Component                 | Technology                       |
| ------------------------- | -------------------------------- |
| Backend                   | FastAPI                          |
| Workflow orchestration    | LangGraph                        |
| LLM                       | OpenAI-compatible API            |
| Structured output         | Pydantic                         |
| General banking retrieval | ChromaDB `.get()` + `.query()`   |
| Issue classification      | Embedding similarity + RapidFuzz |
| Candidate ranking         | Reranking                        |
| Session storage           | Redis                            |
| OCR                       | PaddleOCR                        |
| Observability             | Opik                             |
| Testing                   | Pytest                           |
| Package management        | Poetry                           |
| Runtime                   | Python 3.12                      |

---

# Prerequisites

The following are required:

* Python 3.12
* Poetry
* Redis
* OpenAI-compatible API key

Verify Python:

```bash
python --version
```

Verify Poetry:

```bash
poetry --version
```

Make sure Redis is running before starting the application.

---

# Installation

Install project dependencies using Poetry:

```bash
poetry install
```

You can either activate the Poetry environment:

```bash
poetry shell
```

or run commands directly using:

```bash
poetry run <command>
```

---

# Environment Configuration

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=
OPENAI_MODEL=

OPIK_API_KEY=
OPIK_PROJECT_NAME=
OPIK_WORKSPACE=

REDIS_URL=redis://localhost:6379/0
SESSION_TTL_SECONDS=1800

OCR_LANGS=en
```

## Core Configuration

| Variable              | Description                             |
| --------------------- | --------------------------------------- |
| `OPENAI_API_KEY`      | API key for the configured LLM provider |
| `OPENAI_MODEL`        | LLM model used by the application       |
| `OPIK_API_KEY`        | Opik API key                            |
| `OPIK_PROJECT_NAME`   | Opik project name                       |
| `OPIK_WORKSPACE`      | Opik workspace                          |
| `REDIS_URL`           | Redis connection URL                    |
| `SESSION_TTL_SECONDS` | Session expiration time                 |
| `OCR_LANGS`           | OCR language configuration              |

## Advanced Configuration

The application also exposes configuration values for OCR preprocessing, retrieval/reranking, confidence thresholds, and image handling.

These include:

```text
OCR_TARGET_WIDTH
OCR_MAX_UPSCALE
OCR_CONTRAST_CUTOFF
OCR_WHITESPACE_THRESHOLD
OCR_CROP_PADDING
STATUS_BAR_CROP_PERCENT

RERANK_WEIGHT_*
CONFIDENCE_THRESHOLD
TIE_BREAK_MARGIN

LLM_IMAGE_MAX_DIMENSION
```

These values control implementation-specific tuning such as:

* OCR image preprocessing
* Screenshot cropping
* OCR scaling and contrast
* Issue-classification/reranking weights
* Confidence thresholds
* Tie-breaking behaviour
* Maximum image dimensions passed to the LLM

The exact defaults are defined in:

```text
config.py
```

Only values intended to be overridden through environment variables need to be placed in `.env`.

Never commit `.env` or API keys to the repository.

---

# Knowledge Base and Ingestion

General banking information is stored under:

```text
Data/General_Banking/
```

The knowledge base contains information such as:

* FAQs
* Interest rates
* Branch information
* Service charges
* Banking hours

The ingestion pipeline builds the ChromaDB vector store from this data.

Run:

```bash
python ingestion/ingest.py
```

Or:

```bash
poetry run python ingestion/ingest.py
```

## When to Run Ingestion

Run the ingestion process:

* During initial setup
* After modifying General Banking CSV files
* After adding new banking information
* When rebuilding the vector store

Changes to:

```text
Data/General_Banking/*.csv
```

require the ingestion process to be run again.

---

# Running the Application

Start the FastAPI server:

```bash
uvicorn main:app --reload
```

Or using Poetry:

```bash
poetry run uvicorn main:app --reload
```

---

# API Endpoints

| Method | Endpoint         | Purpose                                |
| ------ | ---------------- | -------------------------------------- |
| `POST` | `/chat`          | Single-turn general banking Q&A        |
| `POST` | `/support/chat`  | Multimodal, multi-turn troubleshooting |
| `POST` | `/upload`        | Raw image upload                       |
| `POST` | `/analyze-image` | Standalone OCR/image analysis          |

---

## `POST /chat`

Handles general banking questions.

```text
User Query
    ↓
Intent
    ↓
Language Detection
    ↓
ChromaDB .get() + .query()
    ↓
Merge by Score
    ↓
LLM Generation
    ↓
Response
```

---

## `POST /support/chat`

Handles multimodal, stateful troubleshooting.

A turn can contain:

```text
message
file
conversation_id
```

Supported input combinations:

```text
Text only
Screenshot only
Text + Screenshot
```

When a screenshot is provided:

```text
Screenshot
    ↓
OCR
    ↓
OCR_TEXT
    ↓
Turn Classification / Issue Classification
    ↓
Resolution Planning
```

---

## `POST /upload`

Handles raw image uploads.

---

## `POST /analyze-image`

Provides standalone image/OCR analysis.

---

# Manual Testing

The repository contains:

```text
support-chat-console.html
```

This is a lightweight manual test interface for:

```text
/support/chat
```

It is useful for debugging multi-turn conversations because it can display information such as:

* Current issue class
* Current troubleshooting step
* Escalation state
* Resolution state
* Planner decisions
* Session state

This makes it easier to inspect the troubleshooting flow turn by turn.

---

# Testing

Run the complete test suite:

```bash
pytest
```

Or:

```bash
poetry run pytest
```

Run tests with verbose output:

```bash
pytest -v
```

Run a specific test file:

```bash
pytest tests/<test_file>.py
```

---

# Session Management

The troubleshooting flow is stateful and uses Redis for session storage.

```text
conversation_id
       │
       ▼
     Redis
       │
       ▼
Current Support State
```

Session state includes information required to continue the troubleshooting flow, such as:

* Current issue class
* Current troubleshooting step
* Previously delivered steps
* Escalation state
* Resolution state
* Conversation metadata

Sessions expire according to:

```env
SESSION_TTL_SECONDS=1800
```

The default is **30 minutes**.

---

# Resolution Planning

The troubleshooting architecture combines:

```text
Issue-specific Knowledge
          +
Conversation State
          +
OCR Evidence
          +
LLM Reasoning
          +
Deterministic Validation
```

The LLM is responsible for choosing the appropriate action, but deterministic rules constrain the final behaviour.

## Planner Decision Flow

```text
                         User Turn
                            │
                            ▼
                   Turn Classification
                            │
                 ┌──────────┼───────────┐
                 │          │           │
              Continue   Resolved    New Issue
                 │                      │
                 │                      ▼
                 │               Issue Classification
                 │                      │
                 │               Hybrid Matching
                 │                      │
                 │                  Reranking
                 │                      │
                 │                      ▼
                 │                Load Step Pool
                 │                      │
                 └──────────┬───────────┘
                            ▼
                   Resolution Planner
                            │
                            ▼
                   Validation Rules
                            │
             ┌──────────────┼──────────────┐
             ▼              ▼              ▼
          Advance        Resolved       Escalate
             │
             ├── Repeat
             │
             └── Clarify
```

### Escalation Behaviour

Escalation is intentionally **conservative but not blind**.

The resolution planner is protected against:

* Resending already delivered steps unnecessarily
* Clarifying twice consecutively
* Exceeding `MAX_STEPS`
* Ignoring relevant untried troubleshooting steps
* Premature escalation

The expected behaviour is:

```text
Relevant untried step exists
        │
        ▼
Try the step
        │
        ▼
Evaluate the next turn
        │
        ├── Continue
        ├── Resolve
        └── Escalate when appropriate
```

If the system escalates on the first turn while relevant, untried steps still exist, this should be treated as a potential planner issue.

Check:

```text
evidence
```

in the response to understand what the planner considered when making the decision.

---

# Important Implementation Notes

## Redis Session State

Session state lives in Redis with a TTL controlled by:

```env
SESSION_TTL_SECONDS
```

Restarting the FastAPI application does not necessarily remove existing sessions if Redis is still running.

---

## Troubleshooting Step Cache

The troubleshooting step pool is loaded from:

```text
Data/issue_resolution_steps.csv
```

and cached in memory using `lru_cache`.

Therefore:

> Changes to `issue_resolution_steps.csv` require an application restart before they take effect.

---

## Screenshot-only Turns

A screenshot does not require accompanying text.

The following is valid:

```text
POST /support/chat
    │
    └── Screenshot
```

The screenshot is processed through OCR and the resulting `OCR_TEXT` is used as evidence by the troubleshooting pipeline.

---

## Text + Screenshot Turns

A user can provide both text and a screenshot:

```text
User Message
     +
Screenshot
     │
     ▼
OCR_TEXT
     │
     ▼
Turn Classifier + Issue Classification
     │
     ▼
Resolution Planner
```

This allows the system to combine what the user explicitly says with information visible in the screenshot.

---

## General Banking Vector Store

The General Banking data is persisted in the vector store.

Changes to:

```text
Data/General_Banking/*.csv
```

require the ingestion script to be run again:

```bash
python ingestion/ingest.py
```

---

# Debugging

## `/chat`

When debugging general banking responses, check:

1. Intent classification
2. Detected language
3. `.get()` results
4. `.query()` results
5. Score-based result merging
6. Generated context
7. Final response language

---

## `/support/chat`

When debugging troubleshooting behaviour, check:

1. `conversation_id`
2. Redis session state
3. Current issue class
4. Current troubleshooting step
5. Previously delivered steps
6. Turn classification
7. OCR output
8. Embedding similarity results
9. RapidFuzz matching results
10. Reranking output
11. Resolution planner action
12. Planner `evidence`
13. Deterministic validation rules
14. Escalation state

---

## OCR

When debugging screenshot processing, check:

1. Uploaded image
2. OCR configuration
3. OCR output
4. `OCR_TEXT`
5. OCR text passed to the turn classifier
6. OCR text passed to issue classification
7. OCR evidence used during resolution planning

---

# Current Limitations

## Devanagari OCR

Devanagari OCR is currently not supported by the **implemented PaddleOCR pipeline**.

This limitation applies specifically to **Devanagari text inside screenshots**.

Direct Devanagari user input is still supported by the chatbot's language detection and response-generation pipeline.

```text
Devanagari typed by user
        │
        └── Supported

Devanagari text inside screenshot
        │
        └── Currently not supported by OCR
```

---

# Quick Start

For a developer who already has Python, Poetry, and Redis configured:

```bash
# Install dependencies
poetry install

# Configure environment variables
# Create and configure .env

# Start Redis

# Build/update the vector store
poetry run python ingestion/ingest.py

# Start the API
poetry run uvicorn main:app --reload

# Run tests
poetry run pytest
```

---

# Project Status

### General Banking

* [x] General banking RAG
* [x] Intent classification
* [x] Language detection
* [x] English support
* [x] Romanized Nepali support
* [x] Devanagari Nepali support
* [x] ChromaDB structured lookup
* [x] ChromaDB similarity search
* [x] Score-based result merging
* [x] Multilingual response generation

### Multimodal Troubleshooting

* [x] Multi-turn troubleshooting
* [x] Redis session management
* [x] Issue classification
* [x] Embedding-based issue matching
* [x] RapidFuzz fuzzy matching
* [x] Issue candidate reranking
* [x] Issue-specific step pools
* [x] LLM resolution planning
* [x] Structured `ResolutionTurn` output
* [x] Deterministic planner validation
* [x] Text-only turns
* [x] Screenshot-only turns
* [x] Text + screenshot turns
* [x] OCR evidence
* [x] Human escalation
* [x] Manual troubleshooting console

### Observability and Testing

* [x] Opik tracing
* [x] Pytest test suite
* [x] Manual testing console

### Known Limitation

* [ ] Devanagari OCR support
