"""A scripted stand-in for the model, to check the path without any AI. It knows the reference fixes."""
import re
import testrepo
class Fake:
    stats = {}
    def ask(self, messages, schema, alive):
        alive(); text = messages[1]["content"]; keys = schema["required"]
        name = re.match(r"Finding (\S+),", text).group(1)
        bug = next((b for b in testrepo.BUGS if b["id"] == name or (name.startswith("HDR-") and f"/{b['id']}:" in text.split("\n\n")[0])), None)
        if "action" in keys: return {"thought": "", "action": "done", "value": ""}
        if "category" in keys: return {"cause": "the cause is known here", "category": "FIXABLE", "file": bug["fix"][0][0], "line": 1, "proof": bug["fix"][0][1], "change": "x", "duplicate_of": ""}
        if "test_code" in keys: return {"thought": "", "test_code": "```python\n" + bug["hidden"] + "```"}
        if "right_reason" in keys: return {"why": "", "right_reason": True}
        return {"cause": "c", "risk": "r", "commit_message": "Fix " + bug["what"], "edits": [{"path": p, "old": o, "new": n} for p, o, n in bug["fix"]]}
def make(): return Fake()
