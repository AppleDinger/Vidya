# 🔌 Model Context Protocol (MCP) Integration

Vidya includes a built-in stdio MCP server ([`src/mcp_server.py`](../src/mcp_server.py)) exposing two tools to external AI coding agents (such as Cursor and Claude Desktop):

- **`search_documents(query: str, k: int = 4, use_hybrid: bool = True, use_reranker: bool = True)`**: Performs hybrid semantic + BM25 search with optional FlashRank reranking over Vidya's persistent local ChromaDB store (`data/chroma_db/`), returning chunks with source filename, page number, chunk index, and relevance score.
- **`list_indexed_documents()`**: Lists all distinct indexed PDFs, page counts, total chunks, and storage path.

---

## Inspect with FastMCP CLI

```bash
mcp dev src/mcp_server.py
```

---

## Connect from Claude Desktop / Cursor

Use [`mcp_config.json.example`](../mcp_config.json.example) as a template:

```json
{
  "mcpServers": {
    "vidya-docs": {
      "command": "python",
      "args": ["src/mcp_server.py"],
      "env": {
        "GEMINI_API_KEY": "your_api_key_here"
      }
    }
  }
}
```
