"""A fake OpenAI-compatible chat endpoint for the end-to-end test. Deterministic, no network.

It looks at the system prompt to decide which of omi-alterego's tasks it is being asked
to do and returns a canned, valid JSON answer. It never logs prompt content.
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

EXTRACT = {
    "episodes": ["Discussed the project timeline"],
    "facts": ["The first draft will be ready by Friday"],
    "action_items": ["Review the draft on Friday"],
    "entities": [{"name": "Draft", "type": "thing"}, {"name": "Project timeline", "type": "topic"}],
    "relations": [{"subject": "Project timeline", "predicate": "depends_on", "object": "Draft"}],
}

REPLIES = [
    ("label recorded conversations", {"tags": ["project timeline", "work planning"]}),
    ("extract structured memory", EXTRACT),
    ("daily recap", {"headline": "A day of planning", "overview": "Planning and reminders.",
                     "highlights": ["Timeline discussed"], "action_items": ["Review the draft"]}),
    ("check whether recent statements", {"matches": []}),
    ("small, concrete next steps", {"suggestions": [
        {"text": "Block time on Friday to review the draft", "category": "planning",
         "reasoning": "An approved task is due"}]}),
    ("how one person writes", {"items": [
        {"section": "style", "text": "Writes direct, plain sentences", "evidence": [0]},
        {"section": "facts", "text": "Talks about project timelines", "evidence": [0]}]}),
    ("automated model of", {"answer": "Yes, I would like to discuss the project timeline [1].",
                            "citations": [1], "unsure": False}),
    ("answer a question about", {"answer": "According to the recordings, the first draft is "
                                 "expected by Friday [1].", "citations": [1]}),
]


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        system = " ".join(m.get("content", "") for m in body.get("messages", [])
                          if m.get("role") == "system")
        reply = next((r for key, r in REPLIES if key in system), {})
        out = json.dumps({
            "choices": [{"message": {"role": "assistant", "content": json.dumps(reply)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10},
        }).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):  # no request logging
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
