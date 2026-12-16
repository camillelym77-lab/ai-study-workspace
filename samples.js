export const sources = [
  {
    "title": "Language Models",
    "passages": [
      {
        "location": "Passage 1",
        "text": "Large language models generate text token by token by estimating the most likely continuation given their context. Temperature adjusts the randomness of token sampling: lower values generally make answers more predictable. The context window limits how many tokens a model can process at one time."
      },
      {
        "location": "Passage 2",
        "text": "Prompt engineering combines an instruction, relevant context, constraints and an output format. Structured output makes it possible for an application to validate an answer against a schema before saving it. A language model can sound confident while making a factual error, so generated answers should be checked against evidence."
      }
    ]
  },
  {
    "title": "Retrieval & Grounding",
    "passages": [
      {
        "location": "Passage 1",
        "text": "Retrieval-augmented generation (RAG) retrieves relevant source passages before giving them to a language model to answer a question. An embedding represents text as a numerical vector so that semantically similar passages can be retrieved even when they use different words. Hybrid search combines keyword matching with vector similarity. A reranker scores the initially retrieved candidates again using both the question and each passage."
      },
      {
        "location": "Passage 2",
        "text": "Grounded answers cite the source document and passage that support each factual claim. When sources lack evidence, the assistant should say that it cannot answer from the available material. Chunking divides a longer document into smaller passages; overlap preserves context that might otherwise be split across boundaries."
      }
    ]
  },
  {
    "title": "Agents & Learning",
    "passages": [
      {
        "location": "Passage 1",
        "text": "An agent uses a model, tools and state to plan and perform tasks. Tool calling lets the application execute a function with validated arguments and return the actual result. A human approval checkpoint pauses a workflow until the user approves or edits consequential changes, such as saving a study schedule."
      },
      {
        "location": "Passage 2",
        "text": "A study agent should honor the test deadline and daily time budget. When there is new quiz evidence or a missed task, the agent can replan to address the weakest topics first. Knowledge mastery should be estimated from observed quiz outcomes and study history, rather than from an unsupported model guess. Active recall asks students to retrieve a concept from memory, and spaced repetition revisits a topic over increasing intervals."
      }
    ]
  },
  {
    "title": "AI Evaluation",
    "passages": [
      {
        "location": "Passage 1",
        "text": "Recall at K measures what fraction of the known relevant passages appears in the first K retrieved results. Mean reciprocal rank rewards finding the first relevant result higher on the list. Precision at K measures the fraction of the first K results that is relevant."
      },
      {
        "location": "Passage 2",
        "text": "Groundedness checks whether a generated answer is supported by the available sources. Citation accuracy checks whether a specific cited passage supports the associated claim. Task success measures whether the agent completed the intended workflow. Latency and token cost help assess whether an approach is practical to operate. A useful benchmark uses the same questions and labels for every competing approach."
      }
    ]
  },
  {
    "title": "ML-101 · Sample course PDF",
    "passages": [
      {
        "location": "Page 4",
        "text": "The prescribed data split in ML-101 is 70% training, 15% validation, and 15% test. Keep the test set untouched until final evaluation."
      }
    ]
  }
];

export const examples = [
  [
    "What does a human approval checkpoint do?",
    [
      2
    ]
  ],
  [
    "How does hybrid search combine keywords and vectors?",
    [
      1
    ]
  ],
  [
    "What is the prescribed data split in ML-101?",
    [
      4
    ]
  ],
  [
    "What does temperature control in a language model?",
    [
      0
    ]
  ],
  [
    "How is mean reciprocal rank calculated?",
    [
      3
    ]
  ],
  [
    "Who won the 2006 FIFA World Cup?",
    []
  ]
];
