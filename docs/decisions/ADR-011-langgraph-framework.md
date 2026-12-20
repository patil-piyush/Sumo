# ADR-011: LangGraph-style agent framework

- **Date:** 2026-12-20
- **Status:** Accepted (owner goal; framework delegated)

## Context
- Learning agent frameworks is an explicit goal; the owner has prior exposure to LangGraph.

## Decision
- Implement the agent as a graph with tool calling and checkpointing using LangGraph, behind a thin internal interface.

## Alternatives considered
- Hand-written tool loop
- LangGraph
- Other agent frameworks

## Reasons
- Directly serves the learning goal
- Built-in state and checkpointing fit the memory plan
- Graph structure maps to the confirmation and clarification flows

## Consequences and trade-offs
- Framework dependency and version churn
- Must keep prompts and tools framework-independent

## Revisit when
- The framework blocks needed behavior or churn becomes costly
