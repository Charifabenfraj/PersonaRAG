from ai_engine.chunking.semantic_chunker import SemanticChunker

chunker = SemanticChunker()

text = """
Artificial intelligence is transforming modern businesses through machine learning and deep learning.
Neural networks analyze large datasets to identify complex patterns and improve automated predictions.
Natural language processing allows computers to understand, interpret, and generate human language.
Researchers develop advanced AI models for computer vision, document analysis, and intelligent assistants.
These technologies help organizations automate repetitive tasks and make better data-driven decisions.

Football is one of the most popular sports in the world and attracts millions of supporters.
Professional teams compete in national leagues and international tournaments throughout the season.
Players train every day to improve their physical condition, tactical awareness, and technical skills.
Coaches analyze matches to develop strategies and prepare their teams for upcoming competitions.
The final result depends on teamwork, discipline, performance, and the decisions made during the match.
"""

print("=" * 65)
print("SEMANTIC TOPIC-BOUNDARY DIAGNOSTIC")
print("=" * 65)

print("Total tokens:", chunker._token_count(text))

sentences = chunker._split_sentences(text)
distances = chunker._get_semantic_distances(sentences)
breakpoints = chunker._get_breakpoints(distances)

print("\nSentence count:", len(sentences))
print("Semantic distances:")
for i, distance in enumerate(distances):
    print(f"Between sentences {i + 1} and {i + 2}: {distance:.4f}")

print("\nDetected breakpoints:", sorted(breakpoints))

chunks = chunker.split_text(text)

print("\nFinal chunks:", len(chunks))
for i, chunk in enumerate(chunks, start=1):
    print(f"\n--- CHUNK {i} ({chunker._token_count(chunk)} tokens) ---")
    print(chunk[:350])
