"""Where the league's data lives.

On Google Cloud the data is kept in Firestore. On a laptop, or in tests,
it is kept in a small JSON file instead, so the site runs with no cloud.
Both stores offer the same functions.
"""

import json
import os
import uuid


class LocalStore:
    """Keeps everything in one JSON file. For laptops and tests."""

    def __init__(self, path):
        self.path = path

    def _load(self):
        if not os.path.exists(self.path):
            return {"swimmers": [], "swims": [], "signups": []}
        with open(self.path, encoding="utf-8") as handle:
            data = json.load(handle)
        data.setdefault("signups", [])
        return data

    def _save(self, data):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)

    def swimmers(self):
        return self._load()["swimmers"]

    def swims(self):
        return self._load()["swims"]

    def add_swimmer(self, swimmer):
        data = self._load()
        swimmer = dict(swimmer, id=uuid.uuid4().hex)
        data["swimmers"].append(swimmer)
        self._save(data)
        return swimmer

    def add_swim(self, swim):
        data = self._load()
        swim = dict(swim, id=uuid.uuid4().hex)
        data["swims"].append(swim)
        self._save(data)
        return swim

    def delete_swim(self, swim_id):
        data = self._load()
        data["swims"] = [s for s in data["swims"] if s["id"] != swim_id]
        self._save(data)

    def update_swimmer(self, swimmer_id, changes):
        data = self._load()
        for swimmer in data["swimmers"]:
            if swimmer["id"] == swimmer_id:
                swimmer.update(changes)
        self._save(data)

    def delete_swimmer(self, swimmer_id):
        """Remove a swimmer and every swim they swam."""
        data = self._load()
        data["swimmers"] = [s for s in data["swimmers"] if s["id"] != swimmer_id]
        data["swims"] = [s for s in data["swims"] if s["swimmer"] != swimmer_id]
        self._save(data)

    def signups(self):
        return self._load()["signups"]

    def add_signup(self, signup):
        data = self._load()
        signup = dict(signup, id=uuid.uuid4().hex)
        data["signups"].append(signup)
        self._save(data)
        return signup

    def update_signup(self, signup_id, changes):
        data = self._load()
        for signup in data["signups"]:
            if signup["id"] == signup_id:
                signup.update(changes)
        self._save(data)

    def delete_signup(self, signup_id):
        data = self._load()
        data["signups"] = [s for s in data["signups"] if s["id"] != signup_id]
        self._save(data)


    # Helpers on race day and survey answers: simple lists by name.
    def items(self, name):
        return self._load().get(name, [])

    def add_item(self, name, item):
        data = self._load()
        item = dict(item, id=uuid.uuid4().hex)
        data.setdefault(name, []).append(item)
        self._save(data)
        return item

    def delete_item(self, name, item_id):
        data = self._load()
        data[name] = [i for i in data.get(name, []) if i["id"] != item_id]
        self._save(data)


class FirestoreStore:
    """Keeps swimmers, swims, sign-ups, helpers and survey answers in Firestore collections."""

    def __init__(self):
        from google.cloud import firestore  # only needed on Google Cloud

        self.db = firestore.Client()

    def _all(self, collection):
        return [dict(doc.to_dict(), id=doc.id) for doc in self.db.collection(collection).stream()]

    def swimmers(self):
        return self._all("swimmers")

    def swims(self):
        return self._all("swims")

    def add_swimmer(self, swimmer):
        ref = self.db.collection("swimmers").document()
        ref.set(swimmer)
        return dict(swimmer, id=ref.id)

    def add_swim(self, swim):
        ref = self.db.collection("swims").document()
        ref.set(swim)
        return dict(swim, id=ref.id)

    def delete_swim(self, swim_id):
        self.db.collection("swims").document(swim_id).delete()

    def update_swimmer(self, swimmer_id, changes):
        self.db.collection("swimmers").document(swimmer_id).update(changes)

    def delete_swimmer(self, swimmer_id):
        """Remove a swimmer and every swim they swam."""
        for doc in self.db.collection("swims").where("swimmer", "==", swimmer_id).stream():
            doc.reference.delete()
        self.db.collection("swimmers").document(swimmer_id).delete()

    def signups(self):
        return self._all("signups")

    def add_signup(self, signup):
        ref = self.db.collection("signups").document()
        ref.set(signup)
        return dict(signup, id=ref.id)

    def update_signup(self, signup_id, changes):
        self.db.collection("signups").document(signup_id).update(changes)

    def delete_signup(self, signup_id):
        self.db.collection("signups").document(signup_id).delete()

    def items(self, name):
        return self._all(name)

    def add_item(self, name, item):
        ref = self.db.collection(name).document()
        ref.set(item)
        return dict(item, id=ref.id)

    def delete_item(self, name, item_id):
        self.db.collection(name).document(item_id).delete()


def make_store():
    """Firestore when DBL_STORE=firestore, otherwise a local file."""
    if os.environ.get("DBL_STORE") == "firestore":
        return FirestoreStore()
    return LocalStore(os.environ.get("DBL_FILE", "league-data.json"))
