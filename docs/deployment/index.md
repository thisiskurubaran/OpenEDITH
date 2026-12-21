---
title: Deployment
description: Deploy Open Edith in production environments
---

# Deployment

Open Edith supports multiple deployment strategies for different environments
and scales.

## Docker

The recommended way to deploy Open Edith in production. Multi-stage builds
with CPU and GPU (NVIDIA CUDA, AMD ROCm) variants.

[:octicons-arrow-right-24: Docker deployment](docker.md)

## systemd (Linux)

Run Open Edith as a managed system service on Linux servers.

[:octicons-arrow-right-24: systemd setup](systemd.md)

## launchd (macOS)

Register Open Edith as a launch agent on macOS.

[:octicons-arrow-right-24: launchd setup](launchd.md)

## API Server

Run Open Edith as an OpenAI-compatible HTTP server via `ultron serve`.

[:octicons-arrow-right-24: API server guide](api-server.md)
