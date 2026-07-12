import json
import os
import tempfile
from typing import Any


class FileStore:
    """JSON/JSONL atomic file storage with helper methods."""

    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def ensure_dir(self, path: str) -> None:
        """Ensure the directory for *path* exists."""
        full = os.path.join(self.data_dir, path)
        parent = os.path.dirname(full)
        os.makedirs(parent, exist_ok=True)

    def _resolve(self, path: str) -> str:
        return os.path.join(self.data_dir, path)

    # ------------------------------------------------------------------
    # JSON
    # ------------------------------------------------------------------
    def read_json(self, path: str) -> dict[str, Any]:
        """Read a JSON file and return its contents.

        Returns an empty dict when the file does not exist.
        """
        full = self._resolve(path)
        if not os.path.isfile(full):
            return {}
        with open(full, encoding="utf-8") as fh:
            return json.load(fh)  # type: ignore[return-value]

    def write_json(self, path: str, data: dict[str, Any]) -> None:
        """Atomically write *data* as JSON to *path*.

        Uses a temporary file followed by os.replace() so that a
        concurrent reader always sees a complete file.
        """
        full = self._resolve(path)
        self.ensure_dir(path)
        fd, tmp_path = tempfile.mkstemp(
            suffix=".tmp",
            prefix=os.path.basename(path) + "_",
            dir=os.path.dirname(full),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                json.dump(data, tmp, ensure_ascii=False, indent=2)
            os.replace(tmp_path, full)
        except Exception:
            # Clean up the temp file on failure
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    # ------------------------------------------------------------------
    # JSONL
    # ------------------------------------------------------------------
    def read_jsonl(self, path: str) -> list[dict[str, Any]]:
        """Read a JSONL file and return a list of dicts."""
        full = self._resolve(path)
        if not os.path.isfile(full):
            return []
        records: list[dict[str, Any]] = []
        with open(full, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    def append_jsonl(self, path: str, record: dict[str, Any]) -> None:
        """Append one JSON-serialised line to a JSONL file."""
        full = self._resolve(path)
        self.ensure_dir(path)
        with open(full, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    # ------------------------------------------------------------------
    # Document cascade helpers
    # ------------------------------------------------------------------
    def remove_doc_from_kg(self, doc_id: str) -> None:
        """Remove every node and edge contributed by *doc_id* from the
        global knowledge graph files.

        A node is removed only if its ``source_doc`` field *equals*
        *doc_id*; if a node has multiple source documents it is kept.
        An edge is removed when its ``doc_id`` field equals *doc_id*.
        """
        # ── Nodes ──────────────────────────────────────────────────────
        nodes_path = "kg/kg_nodes.json"
        nodes_data = self.read_json(nodes_path)
        nodes_in = nodes_data.get("nodes", [])
        nodes_out = [
            n for n in nodes_in
            if n.get("source_doc") != doc_id
        ]
        self.write_json(nodes_path, {"nodes": nodes_out})

        # ── Edges ──────────────────────────────────────────────────────
        edges_path = "kg/kg_edges.json"
        edges_data = self.read_json(edges_path)
        edges_in = edges_data.get("edges", [])
        edges_out = [
            e for e in edges_in
            if e.get("doc_id") != doc_id
        ]
        self.write_json(edges_path, {"edges": edges_out})

    def update_doc_pages(self, doc_id: str, pages: int) -> None:
        """Update the *pages* field of a document in the index."""
        idx = self.read_json("docs_index.json")
        docs = idx.setdefault("documents", {})
        if doc_id in docs:
            docs[doc_id]["pages"] = pages
            self.write_json("docs_index.json", idx)

    def update_doc_status(self, doc_id: str, status: str) -> None:
        """Update the *status* field of a document in the index."""
        idx = self.read_json("docs_index.json")
        docs = idx.setdefault("documents", {})
        if doc_id in docs:
            docs[doc_id]["status"] = status
            self.write_json("docs_index.json", idx)

    # ------------------------------------------------------------------
    # Knowledge Graph merge & management
    # ------------------------------------------------------------------

    def load_kg_nodes(self) -> list[dict[str, Any]]:
        """Load all nodes from the global KG."""
        return self.read_json("kg/kg_nodes.json").get("nodes", [])

    def load_kg_edges(self) -> list[dict[str, Any]]:
        """Load all edges from the global KG."""
        return self.read_json("kg/kg_edges.json").get("edges", [])

    def save_kg_nodes(self, nodes: list[dict[str, Any]]) -> None:
        """Atomically replace the global node list."""
        self.write_json("kg/kg_nodes.json", {"nodes": nodes})

    def save_kg_edges(self, edges: list[dict[str, Any]]) -> None:
        """Atomically replace the global edge list."""
        self.write_json("kg/kg_edges.json", {"edges": edges})

    def merge_kg(
        self,
        doc_id: str,
        new_nodes: list[dict[str, Any]],
        new_edges: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Merge a document's new nodes & edges into the global KG.

        Idempotent merge — if *doc_id* already contributed nodes or edges
        they are first removed, then the new data is merged and deduped.

        Node dedup key:  ``(name.lower(), type)``
        Edge dedup key:  ``(min(src,tgt), max(src,tgt), doc_id)``

        Returns:
            (merged_nodes, merged_edges) after insertion.
        """
        # 1. Load existing state
        existing_nodes = self.load_kg_nodes()
        existing_edges = self.load_kg_edges()

        # 2. Remove old data from this doc_id (for idempotent rebuild)
        surviving_nodes = [
            n for n in existing_nodes
            if n.get("source_doc") != doc_id
        ]
        surviving_edges = [
            e for e in existing_edges
            if e.get("doc_id") != doc_id
        ]

        # 3. Merge nodes — dedup by (name.lower(), type)
        seen: set[tuple[str, str]] = set()
        merged_nodes: list[dict[str, Any]] = []

        for n in surviving_nodes:
            key = (n.get("name", "").lower(), n.get("type", ""))
            if key not in seen:
                seen.add(key)
                merged_nodes.append(n)

        for n in new_nodes:
            key = (n.get("name", "").lower(), n.get("type", ""))
            if key not in seen:
                seen.add(key)
                merged_nodes.append(n)

        # 4. Merge edges — dedup by (min(src,tgt), max(src,tgt), doc_id)
        edge_seen: set[tuple[str, str, str]] = set()
        merged_edges: list[dict[str, Any]] = []

        for e in surviving_edges:
            src, tgt, did = e.get("source", ""), e.get("target", ""), e.get("doc_id", "")
            key = (min(src, tgt), max(src, tgt), did)
            if key not in edge_seen:
                edge_seen.add(key)
                merged_edges.append(e)

        for e in new_edges:
            src, tgt, did = e.get("source", ""), e.get("target", ""), e.get("doc_id", "")
            key = (min(src, tgt), max(src, tgt), did)
            if key not in edge_seen:
                edge_seen.add(key)
                merged_edges.append(e)

        # 5. Persist
        self.save_kg_nodes(merged_nodes)
        self.save_kg_edges(merged_edges)

        return merged_nodes, merged_edges
