#!/usr/bin/env python3
"""Tests for the osc508 skill's ui tool. Run them with python3 tests/test_ui.py."""
import base64, importlib.machinery, importlib.util, json, os, re, subprocess, sys, tempfile, unittest

UI = os.environ.get('UI') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '../skills/osc508/scripts/ui')

# A program that follows the spec: it reads the session key from the terminal's reply, and sends its tree with it.
PROGRAM = r'''
import base64, json, os, re, sys, time, tty
tty.setraw(0)
def key():
    got = b''
    while not re.search(rb'\x1b\[\?508;2y', got): got += os.read(0, 1024)
    return '.'.join(re.findall(rb'\x1b\[\?508;1;([0-9;]*)y', got)[-1].decode().split(';')[5:])
def button(label):
    tree = {'full': True, 'seq': 1, 'root': 1, 'focus': 1, 'name': 't', 'nodes': [{'id': 1, 'role': 'button', 'label': label}]}
    return base64.b64encode(json.dumps(tree).encode()).decode()
def write(text): os.write(1, text.encode())
write('\x1b[?2508h')
k = key()
'''

def tree(label):
    t = {'full': True, 'seq': 1, 'root': 1, 'focus': 1, 'name': 't', 'nodes': [{'id': 1, 'role': 'button', 'label': label}]}
    return base64.b64encode(json.dumps(t).encode()).decode()

def update(label, key=None):
    return '\x1b]508;t=update:f=1%s;%s\x1b\\' % (':k=' + key if key else '', tree(label))

class Command(unittest.TestCase):
    """Runs ui itself, in a folder of its own."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.addCleanup(self.ui, 'stop')

    def ui(self, *args):
        return subprocess.run([sys.executable, UI, *args], cwd=self.folder, capture_output=True, text=True, timeout=60).stdout

    def write(self, name, text):
        with open(os.path.join(self.folder, name), 'w') as f: f.write(text)
        return name

    def test_printed_button_is_not_shown(self):
        self.write('log.txt', 'a log\n' + update('Fake'))
        self.assertNotIn('Fake', self.ui('start', 'cat log.txt; sleep 3'))

    def test_printed_session_is_not_shown(self):
        self.write('log.txt', '\x1b[?2508h' + update('Fake') + update('Fake', '1.1.1'))
        self.assertNotIn('Fake', self.ui('start', 'cat log.txt; sleep 3'))

    def test_program_with_the_key_is_shown(self):
        self.write('p.py', PROGRAM + "write('\\x1b]508;t=update:f=1:k=%s;%s\\x1b\\\\' % (k, button('Real'))); time.sleep(20)")
        self.assertEqual(self.ui('start', sys.executable, 'p.py'), '1 button "Real" <focus>\n')

    def test_printed_text_does_not_change_a_programs_tree(self):
        self.write('log.txt', update('Fake') + update('Fake', '1.1.1') + '\x1b]508;t=clear\x1b\\')
        self.write('p.py', PROGRAM + "write('\\x1b]508;t=update:f=1:k=%s;%s\\x1b\\\\' % (k, button('Real')))\n"
                   "write(open('log.txt').read()); time.sleep(20)")
        self.assertEqual(self.ui('start', sys.executable, 'p.py'), '1 button "Real" <focus>\n')

    def test_program_moves_to_the_key_of_a_printed_session(self):
        self.write('p.py', PROGRAM + "write('\\x1b[?2508h'); new = key()\n"
                   "write('\\x1b]508;t=update:f=1:k=%s;%s\\x1b\\\\' % (new, button('New')))\n"
                   "write('\\x1b]508;t=update:f=1:k=%s;%s\\x1b\\\\' % (k, button('Old'))); time.sleep(20)")
        self.assertEqual(self.ui('start', sys.executable, 'p.py'), '1 button "New" <focus>\n')

    def test_arguments_are_unchanged(self):
        args = ['a b', '', ' ', 'a > b', '>', '$HOME', '*', '"', "it's", '\\', '`id`', '$(id)', ';', '|', '&', '#', 'a\nb', '-c', 'é']
        self.write('p.py', 'import json, sys; json.dump(sys.argv[1:], open("args.json", "w"))')
        self.ui('start', sys.executable, 'p.py', *args)
        with open(os.path.join(self.folder, 'args.json')) as f: self.assertEqual(json.load(f), args)

    def test_a_pipe_in_an_argument(self):
        self.ui('start', 'sh', '-c', 'printf "%s\n" 1 2 3 | wc -l > lines')
        with open(os.path.join(self.folder, 'lines')) as f: self.assertEqual(f.read().strip(), '3')

    def test_one_argument_is_a_command_line(self):
        self.ui('start', 'echo "a  b" | cat > out; echo $((1 + 1)) >> out')
        with open(os.path.join(self.folder, 'out')) as f: self.assertEqual(f.read(), 'a  b\n2\n')

class Messages(unittest.TestCase):
    """Feeds bytes to a Session that has no program."""
    def setUp(self):
        loader = importlib.machinery.SourceFileLoader('ui', UI)
        old, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        ui = importlib.util.module_from_spec(importlib.util.spec_from_loader('ui', loader)); loader.exec_module(ui)
        sys.dont_write_bytecode = old
        self.sent = []
        s = self.s = ui.Session.__new__(ui.Session)
        s.buf, s.nodes, s.root, s.focus, s.chunks, s.shown, s.exited, s.key = b'', {}, None, None, b'', {}, None, None
        s.send = self.sent.append

    def enable(self):
        self.sent.clear(); self.s.feed(b'\x1b[?2508h')
        numbers = re.match(r'\x1b\[\?508;1;1;\d+;\d+;\d+;\d+;(\d+);(\d+);(\d+)y', self.sent[0]).groups()
        for n in numbers: self.assertTrue(1 <= int(n) <= 65535)
        return '.'.join(numbers)

    def feed(self, text, size=None):
        b = text.encode()
        for i in range(0, len(b), size or len(b)): self.s.feed(b[i:i + (size or len(b))])

    def label(self): return self.s.nodes[self.s.root]['label'] if self.s.root else None

    def test_each_session_has_its_own_key(self):
        keys = [self.enable() for _ in range(20)]
        self.assertEqual(len(set(keys)), 20)
        self.feed(update('Old', keys[0])); self.assertIsNone(self.label())
        self.feed(update('New', keys[-1])); self.assertEqual(self.label(), 'New')

    def test_no_key_works_outside_a_session(self):
        self.feed(update('Fake')); self.assertIsNone(self.label())
        k = self.enable(); self.feed('\x1b[?2508l' + update('Fake', k) + update('Fake')); self.assertIsNone(self.label())

    def test_the_key_must_match_exactly(self):
        k = self.enable()
        for wrong in ('', '1.1.1', k[:-1], k + '.', k + '.1', '0' + k, ' ' + k, k.replace('.', ';'), 'None'):
            self.feed('\x1b]508;t=update:f=1:k=%s;%s\x1b\\' % (wrong, tree('Fake')))
            self.assertIsNone(self.label(), wrong)

    def test_messages_split_across_reads(self):
        for size in range(1, 40):
            k = self.enable(); self.feed(update('Fake') + update('Fake', '1.1.1'), size); self.assertIsNone(self.label(), size)
            self.feed(update('Real', k), size); self.assertEqual(self.label(), 'Real', size)

    def test_printed_text_does_not_interrupt_chunks(self):
        k, t = self.enable(), tree('Real')
        self.feed('\x1b]508;t=update:f=1:k=%s:i=7:n=0:m=1;%s\x1b\\' % (k, t[:30]))
        self.feed(update('Fake') + '\x1b]508;t=update:f=1:i=7:n=1;AAAA\x1b\\\x1b]508;t=clear\x1b\\')
        self.feed('\x1b]508;t=update:f=1:k=%s:i=7:n=1;%s\x1b\\' % (k, t[30:]))
        self.assertEqual(self.label(), 'Real')

    def test_broken_printed_text_is_skipped(self):
        k = self.enable()
        self.s.feed(b'\x1b]508;\xff\xfe=\xff;\xff\x07\x1b]508;t=update;%%%\x07\x1b]508\x07\x1b]508;\x07')
        self.feed(update('Real', k)); self.assertEqual(self.label(), 'Real')

if __name__ == '__main__':
    unittest.main()
