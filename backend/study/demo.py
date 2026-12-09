COURSE_NAME = "AI Product Fundamentals"

DOCUMENTS = {
    "Language Models.txt": """Large language models generate text token by token by estimating the most likely continuation given their context. Temperature adjusts the randomness of token sampling: lower values generally make answers more predictable. The context window limits how many tokens a model can process at one time.

Prompt engineering combines an instruction, relevant context, constraints and an output format. Structured output makes it possible for an application to validate an answer against a schema before saving it. A language model can sound confident while making a factual error, so generated answers should be checked against evidence.""",
    "Retrieval & Grounding.txt": """Retrieval-augmented generation (RAG) retrieves relevant source passages before giving them to a language model to answer a question. An embedding represents text as a numerical vector so that semantically similar passages can be retrieved even when they use different words. Hybrid search combines keyword matching with vector similarity. A reranker scores the initially retrieved candidates again using both the question and each passage.

Grounded answers cite the source document and passage that support each factual claim. When sources lack evidence, the assistant should say that it cannot answer from the available material. Chunking divides a longer document into smaller passages; overlap preserves context that might otherwise be split across boundaries.""",
    "Agents & Learning.txt": """An agent uses a model, tools and state to plan and perform tasks. Tool calling lets the application execute a function with validated arguments and return the actual result. A human approval checkpoint pauses a workflow until the user approves or edits consequential changes, such as saving a study schedule.

A study agent should honor the test deadline and daily time budget. When there is new quiz evidence or a missed task, the agent can replan to address the weakest topics first. Knowledge mastery should be estimated from observed quiz outcomes and study history, rather than from an unsupported model guess. Active recall asks students to retrieve a concept from memory, and spaced repetition revisits a topic over increasing intervals.""",
    "AI Evaluation.txt": """Recall at K measures what fraction of the known relevant passages appears in the first K retrieved results. Mean reciprocal rank rewards finding the first relevant result higher on the list. Precision at K measures the fraction of the first K results that is relevant.

Groundedness checks whether a generated answer is supported by the available sources. Citation accuracy checks whether a specific cited passage supports the associated claim. Task success measures whether the agent completed the intended workflow. Latency and token cost help assess whether an approach is practical to operate. A useful benchmark uses the same questions and labels for every competing approach.""",
}

QUESTIONS = [
    ("How are language models generating text?", ["Language Models.txt"]),
    ("What does lower temperature change?", ["Language Models.txt"]),
    ("Why can a model not read unlimited tokens in a single request?", ["Language Models.txt"]),
    ("Which parts belong in a good prompt instruction?", ["Language Models.txt"]),
    ("How can the application validate structured output?", ["Language Models.txt"]),
    ("What is retrieval-augmented generation?", ["Retrieval & Grounding.txt"]),
    ("What does an embedding represent?", ["Retrieval & Grounding.txt"]),
    ("How does hybrid search compare keyword matching and vector similarity?", ["Retrieval & Grounding.txt"]),
    ("What does the reranker do to retrieved candidates?", ["Retrieval & Grounding.txt"]),
    ("Why does chunk overlap preserve context?", ["Retrieval & Grounding.txt"]),
    ("How does an agent execute a tool using validated arguments?", ["Agents & Learning.txt"]),
    ("When does a human approval checkpoint pause the workflow?", ["Agents & Learning.txt"]),
    ("How should a study agent react when a learner misses a task?", ["Agents & Learning.txt"]),
    ("What is the difference between active recall and spaced repetition?", ["Agents & Learning.txt"]),
    ("How does mean reciprocal rank reward a higher result?", ["AI Evaluation.txt"]),
    ("How do recall and precision at K differ?", ["AI Evaluation.txt"]),
    ("Which metrics reveal whether a system is practical to operate?", ["AI Evaluation.txt"]),
    ("How could you check that citations from a RAG answer support its factual claims?",
     ["Retrieval & Grounding.txt", "AI Evaluation.txt"]),
    ("How can model output schemas and human approval work together when saving plans?",
     ["Language Models.txt", "Agents & Learning.txt"]),
    ("How does a study agent use quiz evidence, and how could you measure its task success?",
     ["Agents & Learning.txt", "AI Evaluation.txt"]),
    ("Who won the 2006 FIFA World Cup?", []),
    ("What is the boiling point of liquid nitrogen?", []),
    ("Where is the nearest train station to the Louvre?", []),
    ("How do groundedness and citation accuracy differ?", ["AI Evaluation.txt"]),
    ("为什么学习计划需要基于测验反馈重新规划？", ["Agents & Learning.txt"]),
    ("Which embedding model was used to train the first commercial RAG system?", []),
    ("What exact token price does this provider charge in Singapore?", []),
    ("What score did learner Mei receive on her RAG quiz?", []),
    ("Which public benchmark proves this application is the fastest on the market?", []),
    ("What is the course instructor’s private phone number?", []),
]
