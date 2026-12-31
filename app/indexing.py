"""Inverted index over title, tag, and body fields.

Postings map each term to the documents containing it together with
per field term counts, which is everything field weighted ranking
needs without rescanning document text at query time. The index
supports incremental add, update, and remove so catalog edits take
effect immediately, and it tracks document lengths for normalization.
"""

from collections import Counter

from app.documents import field_terms


class InvertedIndex:
    def __init__(self, documents=None):
        self.postings = {}
        self.doc_lengths = {}
        self.field_lengths = {}
        self.documents = {}
        for doc in documents or []:
            self.add(doc)

    def __len__(self):
        return len(self.documents)

    def __contains__(self, doc_id):
        return doc_id in self.documents

    def add(self, doc):
        doc_id = doc["id"]
        if doc_id in self.documents:
            self.remove(doc_id)
        terms = field_terms(doc)
        self.documents[doc_id] = doc
        self.field_lengths[doc_id] = {
            field: len(values) for field, values in terms.items()}
        self.doc_lengths[doc_id] = sum(self.field_lengths[doc_id].values())
        counters = {field: Counter(values)
                    for field, values in terms.items()}
        vocabulary = set()
        for counter in counters.values():
            vocabulary.update(counter)
        for term in vocabulary:
            entry = self.postings.setdefault(term, {})
            entry[doc_id] = {
                field: counters[field].get(term, 0)
                for field in ("title", "tags", "body")
            }
        return doc_id

    def update(self, doc):
        return self.add(doc)

    def remove(self, doc_id):
        if doc_id not in self.documents:
            return False
        terms = field_terms(self.documents[doc_id])
        vocabulary = set()
        for values in terms.values():
            vocabulary.update(values)
        for term in vocabulary:
            entry = self.postings.get(term)
            if entry is None:
                continue
            entry.pop(doc_id, None)
            if not entry:
                del self.postings[term]
        del self.documents[doc_id]
        self.doc_lengths.pop(doc_id, None)
        self.field_lengths.pop(doc_id, None)
        return True

    def document_frequency(self, term):
        return len(self.postings.get(term, {}))

    def posting(self, term):
        return self.postings.get(term, {})

    def vocabulary(self):
        return sorted(self.postings)

    def average_length(self):
        if not self.doc_lengths:
            return 0.0
        return sum(self.doc_lengths.values()) / len(self.doc_lengths)

    def average_field_length(self, field):
        if not self.field_lengths:
            return 0.0
        total = sum(lengths.get(field, 0)
                    for lengths in self.field_lengths.values())
        return total / len(self.field_lengths)

    def stats(self):
        return {
            "documents": len(self.documents),
            "vocabulary": len(self.postings),
            "average_length": self.average_length(),
            "postings": sum(len(entry) for entry in self.postings.values()),
        }
