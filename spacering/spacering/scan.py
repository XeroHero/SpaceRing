import os
import threading
from dataclasses import dataclass, field

# Items smaller than this share of the viewed folder are grouped into "smaller items".
MIN_FRACTION = 0.002


@dataclass(slots=True, eq=False)
class Node:
    name: str
    size: int = 0
    is_dir: bool = False
    children: list["Node"] = field(default_factory=list)


class Scan:
    """Walks a folder tree in a background thread and keeps it in memory for browsing."""

    def __init__(self, root: str):
        self.root_path = os.path.abspath(root)
        self.root = Node(self.root_path, is_dir=True)
        self.files = 0
        self.bytes = 0
        self.unreadable = 0
        self.done = False
        self._cancelled = False

    def start(self) -> "Scan":
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def cancel(self) -> None:
        self._cancelled = True

    def _run(self) -> None:
        # Iterative walk: deep trees (node_modules, long paths) can't overflow the stack.
        stack = [(self.root, self.root_path)]
        visited = []
        while stack and not self._cancelled:
            node, path = stack.pop()
            visited.append(node)
            try:
                with os.scandir(path) as entries:
                    for entry in entries:
                        child = self._node_for(entry, stack)
                        if child:
                            node.children.append(child)
            except OSError:
                self.unreadable += 1
        # Parents are visited before their children, so summing in reverse is bottom-up.
        for node in reversed(visited):
            node.size = sum(child.size for child in node.children)
        self.done = True

    def _node_for(self, entry: os.DirEntry, stack: list) -> Node | None:
        try:
            if entry.is_symlink() or _is_junction(entry):
                return None
            if entry.is_dir(follow_symlinks=False):
                child = Node(entry.name, is_dir=True)
                stack.append((child, entry.path))
                return child
            size = entry.stat(follow_symlinks=False).st_size
        except OSError:
            self.unreadable += 1
            return None
        self.files += 1
        self.bytes += size
        return Node(entry.name, size)

    def find(self, path: str) -> list[Node] | None:
        """Returns the chain of nodes from the scan root down to `path`, or None."""
        try:
            rel = os.path.relpath(os.path.abspath(path), self.root_path)
        except ValueError:  # different drive on Windows
            return None
        chain = [self.root]
        if rel == ".":
            return chain
        for part in rel.split(os.sep):
            child = next((c for c in chain[-1].children if c.name == part), None)
            if child is None:
                return None
            chain.append(child)
        return chain

    def view(self, path: str, depth: int = 6) -> dict | None:
        chain = self.find(path)
        if chain is None:
            return None
        node = chain[-1]
        canonical = os.path.join(self.root_path, *(n.name for n in chain[1:]))
        return _to_json(node, canonical, depth, max(node.size * MIN_FRACTION, 1))

    def remove(self, path: str) -> None:
        """Drops an item from the tree after it was deleted on disk."""
        chain = self.find(path)
        if not chain or len(chain) < 2:
            raise KeyError(path)
        item = chain.pop()
        chain[-1].children.remove(item)
        for ancestor in chain:
            ancestor.size -= item.size


def _is_junction(entry: os.DirEntry) -> bool:
    # Windows junctions (e.g. "Application Data") loop back into the tree.
    return getattr(entry, "is_junction", lambda: False)()


def _to_json(node: Node, path: str, depth: int, min_size: float) -> dict:
    out = {"name": node.name, "path": path, "size": node.size, "dir": node.is_dir}
    if node.is_dir and depth > 0:
        children = sorted(node.children, key=lambda c: c.size, reverse=True)
        shown = [c for c in children if c.size >= min_size]
        hidden = children[len(shown):]
        out["children"] = [
            _to_json(c, os.path.join(path, c.name), depth - 1, min_size) for c in shown
        ]
        if hidden:
            out["children"].append({
                "name": f"{len(hidden):,} smaller items",
                "size": sum(c.size for c in hidden),
                "other": True,
            })
    return out
