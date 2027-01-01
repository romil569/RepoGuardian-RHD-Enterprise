"""Attack checks on this laptop's own app only. Bodies are empty, so a request that got through would change nothing (422)."""
import http.client, socket, subprocess, sys
def ask(ip, port, method="GET", path="/", host=None, origin=None, extra=None):
    c = http.client.HTTPConnection(ip, port, timeout=8)
    try:
        c.putrequest(method, path, skip_host=True); c.putheader("Host", host or f"127.0.0.1:{port}")
        if origin is not None: c.putheader("Origin", origin)
        for k, v in (extra or {}).items(): c.putheader(k, v)
        body = b"{}" if method == "POST" else b""
        if body: c.putheader("Content-Type", "application/json"); c.putheader("Content-Length", str(len(body)))
        c.endheaders(body or None); r = c.getresponse(); text = r.read(160).decode("utf-8", "replace").replace("\n", " ")
        return f"{r.status} acao={r.getheader('access-control-allow-origin')} loc={r.getheader('location')} | {text[:130]}"
    except OSError as e: return f"REFUSED/{type(e).__name__}: {e}"
    finally: c.close()
L = "127.0.0.1"
for port, get, post in ((8000, "/api/repositories", "/api/repositories/connect"), (3000, "/", "/")):
    print(f"--- port {port}")
    print("baseline GET            ", ask(L, port, "GET", get))
    print("baseline POST no Origin ", ask(L, port, "POST", post))
    print("baseline POST own Origin", ask(L, port, "POST", post, origin="http://127.0.0.1:3000"))
    print("wrong Host GET          ", ask(L, port, "GET", get, host="evil.example"))
    print("wrong Host:port GET     ", ask(L, port, "GET", get, host=f"evil.example:{port}"))
    print("wrong Host POST         ", ask(L, port, "POST", post, host="evil.example"))
    print("evil Origin POST        ", ask(L, port, "POST", post, origin="https://evil.example"))
    print("evil Origin=Host POST   ", ask(L, port, "POST", post, host="evil.example", origin="http://evil.example"))
    print("Origin null POST        ", ask(L, port, "POST", post, origin="null"))
    print("lookalike Origin POST   ", ask(L, port, "POST", post, origin="http://127.0.0.1:3000.evil.example"))
    print("evil Origin GET (CORS)  ", ask(L, port, "GET", get, origin="https://evil.example"))
own = sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)} - {L})
print("--- own network addresses:", len(own))
for n, ip in enumerate(own, 1):
    for port in (8000, 3000): print(f"network address {n} port {port}:", ask(ip, port, host=f"{ip}:{port}").replace(ip, "<own address>"))
print("--- netstat"); print("\n".join(x for x in subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout.splitlines() if "LISTENING" in x and (":8000 " in x or ":3000 " in x)))
print("--- netstat IPv6"); print("\n".join(x for x in subprocess.run(["netstat", "-ano", "-p", "TCPv6"], capture_output=True, text=True).stdout.splitlines() if "LISTENING" in x and (":8000 " in x or ":3000 " in x)) or "none")
