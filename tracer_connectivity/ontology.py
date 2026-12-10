"""Structure hierarchy with precomputed lookups."""

from collections import Counter


class Ontology:
    def __init__(self, structures, excluded=None):
        self.excluded = dict(excluded or {})
        self._path = {int(s): list(p) for s, p in zip(structures.index, structures["id_path"])}
        self._acronym = dict(zip(structures.index.astype(int), structures["acronym"]))
        self._name = dict(zip(structures.index.astype(int), structures["name"]))
        self._descendants = {}
        for sid, path in self._path.items():
            for ancestor in path:
                self._descendants.setdefault(ancestor, set()).add(sid)
        self._excluded_ids = set()
        for root in self.excluded:
            self._excluded_ids |= self._descendants.get(int(root), set())
        self._partition = {int(s) for s in structures.index[structures["in_partition"].astype(bool)]
                           if int(s) not in self._excluded_ids}

    def __contains__(self, sid):
        return int(sid) in self._path

    def acronym(self, sid):
        return self._acronym[int(sid)]

    def name(self, sid):
        return self._name[int(sid)]

    def id_path(self, sid):
        return self._path[int(sid)]

    def descendants(self, sid):
        """sid and every structure below it."""
        return set(self._descendants.get(int(sid), {int(sid)}))

    def is_excluded(self, sid):
        return int(sid) in self._excluded_ids

    def partition_ids(self):
        """Non-overlapping structures used for injection QC and ranking."""
        return set(self._partition)

    def lookup(self, token):
        """Structure id from an id ('909') or an acronym (case-insensitive if unambiguous)."""
        token = token.strip()
        if token.isdigit():
            if int(token) not in self._path:
                raise ValueError(f"Unknown structure id: {token}")
            return int(token)
        for match in (lambda a: a == token, lambda a: a.lower() == token.lower()):
            found = [s for s, a in self._acronym.items() if match(a)]
            if len(found) == 1:
                return found[0]
        raise ValueError(f"Unknown or ambiguous structure acronym: {token!r}")

    def selectable_ids(self):
        """Partition structures and all their ancestors: the possible regions."""
        out = set(self._partition)
        for sid in self._partition:
            out.update(self._path[sid][:-1])
        return {s for s in out if not self.is_excluded(s)}

    def experiment_counts(self, primary_structure_ids):
        """Experiments per structure, counting each experiment at every ancestor of
        its primary injection structure."""
        counts = Counter()
        for sid in primary_structure_ids:
            for ancestor in self._path.get(int(sid), []):
                counts[ancestor] += 1
        return counts
