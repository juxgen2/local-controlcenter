from studio_control.scanner import detect_technology, discovered_key, is_system_process, normalize_cmdline


def test_detect_technology():
    assert detect_technology("/usr/bin/python3", ["python3", "-m", "http.server"], "python3") == "Python"
    assert detect_technology("/opt/homebrew/bin/node", ["node", "server.js"], "node") == "Node.js"
    assert detect_technology("/usr/lib/jvm/bin/java", ["java", "-jar", "app.jar"], "java") == "Java"
    assert detect_technology("/usr/local/bin/docker-proxy", [], "docker-proxy") == "Docker"
    assert detect_technology("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [], "Google Chrome") != "Go"


def test_is_system_process():
    assert is_system_process("launchd", "/sbin/launchd", "root", "alice") is True
    assert is_system_process("Python", "/Users/alice/.venv/bin/python", "alice", "alice") is False
    assert is_system_process("daemon", "/usr/sbin/daemon", "daemon", "alice") is True


def test_discovered_key_stable_across_pid():
    cmd = ["/Users/alice/.venv/bin/python", "-m", "http.server", "8000"]
    assert discovered_key("/proj", cmd) == discovered_key("/proj", cmd)
    # changement de venv, même exécutable → même clé
    assert discovered_key("/proj", cmd) == discovered_key("/proj", ["/opt/python/bin/python", "-m", "http.server", "8000"])
    assert discovered_key("/proj", cmd) != discovered_key("/other", cmd)


def test_normalize_cmdline_basename():
    assert normalize_cmdline(["/a/b/python3", "-m", "http.server"]) == "python3 -m http.server"