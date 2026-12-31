#!/usr/bin/env python3
"""Static validator for Splunk SOAR playbook modules.

Checks the structural rules the automation engine and the Visual Playbook Editor impose,
which a plain Python linter cannot know about. It cannot verify that an action name, asset
or result datapath exists on the target instance -- only a real import and run can.

    python3 validate_playbook.py playbook.py [more.py ...] [--strict] [--json]
    python3 validate_playbook.py --custom-function my_cf.py

Exit code 1 when there are errors (or, with --strict, any findings at all).
"""

import argparse
import ast
import json
import re
import sys

CALLBACK_KWARGS = {"action", "success", "container", "results", "handle"}
CF_CALLBACK_KWARGS = {"custom_function", "success", "container", "results", "handle"}
ARTIFACT_TOP_LEVEL = {"cef", "id"}
ENGINE_ONLY_APIS = {"act", "custom_function", "playbook", "save_object", "get_object",
                    "save_data", "get_data", "prompt", "prompt2", "task"}
SECRET_NAME = re.compile(r"(?i)(api[_-]?key|auth[_-]?token|ph[_-]?auth|password|passwd|secret|credential)")
DATAPATH_ARTIFACT = re.compile(r"^(?:(?P<block>[A-Za-z_][\w]*):)?artifact:\*\.(?P<first>[A-Za-z_][\w]*)")
ES_ASSET = "builtin_mc_connector"
ES_ACTION_HINT = re.compile(r"(finding|investigation|risk modifier|response plan|current phase)")
# Parameters every observed Enterprise Security connector version requires. Newer versions may
# require more; the connector on the target instance is the authority.
ES_REQUIRED = {
    "add finding or investigation note": {"id", "content"},
    "add finding to investigation": {"id"},
    "add investigation file": {"id", "data", "file_name", "source_type"},
    "add response plan": {"id", "response_template_id"},
    "add task note": {"id", "title", "content", "phase_id", "response_plan_id", "task_id"},
    "create event": {"id", "pairs"},
    "create risk modifier of a risk entity": {"entity"},
    "get events": {"id"},
    "get finding by id": {"id"},
    "get finding or investigation": {"id"},
    "get notes in finding or investigation": {"id"},
    "get phase id": {"id", "phase_name", "response_template_name"},
    "get task id": {"id", "task_name", "phase_name", "response_template_name"},
    "refresh finding or investigation": {"id"},
    "set custom fields": {"incident_id", "pairs"},
    "start investigations": {"name"},
    "update finding or investigation": {"id"},
    "update task in current phase": {"id", "task_id"},
}
ES_RENAMED = {
    "add incident file": "add investigation file",
    "add incident note": "add finding or investigation note",
    "add task": "add task to current phase",
    "create events": "create event",
    "create incidents": "start investigations",
    "delete incident file": "delete file attachments",
    "delete incident note": "delete finding or investigation note",
    "get files in incident": "list file attachments",
    "get incident": "get finding or investigation",
    "get notes in incident": "get notes in finding or investigation",
    "get phase": "get current phase",
    "get response templates": "get response plans",
    "get tasks": "get investigation tasks",
    "remove summary fields": "remove custom fields",
    "set phase": "set current phase",
    "set summary fields": "set custom fields",
    "update events": "update event",
    "update incident note": "update finding or investigation note",
    "update incidents": "update finding or investigation",
    "update task": "update task in current phase",
}
RESULT_HEADERLESS = re.compile(r"^(?:action_result|custom_function_result)\b")


class Finding:
    def __init__(self, level, code, line, message):
        self.level = level
        self.code = code
        self.line = line
        self.message = message

    def as_dict(self):
        return {"level": self.level, "code": self.code, "line": self.line, "message": self.message}


class PlaybookValidator(ast.NodeVisitor):
    def __init__(self, tree, source, is_custom_function=False):
        self.tree = tree
        self.source = source
        self.is_custom_function = is_custom_function
        self.findings = []
        self.functions = {}
        self.decorated = set()
        self.callback_targets = set()
        self.called_functions = set()
        self.block_names = {}
        self.discarded_calls = set()

    # -- helpers -----------------------------------------------------------

    def error(self, node, code, message):
        self.findings.append(Finding("error", code, getattr(node, "lineno", 0), message))

    def warn(self, node, code, message):
        self.findings.append(Finding("warning", code, getattr(node, "lineno", 0), message))

    @staticmethod
    def _phantom_api(node):
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            if func.value.id == "phantom":
                return func.attr
        return None

    @staticmethod
    def _kwarg(node, name):
        for kw in node.keywords:
            if kw.arg == name:
                return kw.value
        return None

    @staticmethod
    def _const_str(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        return None

    # -- collection passes -------------------------------------------------

    def collect(self):
        for node in self.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.functions[node.name] = node
                for dec in node.decorator_list:
                    target = dec.func if isinstance(dec, ast.Call) else dec
                    if isinstance(target, ast.Attribute) and target.attr == "playbook_block":
                        self.decorated.add(node.name)

        for node in ast.walk(self.tree):
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                self.discarded_calls.add(id(node.value))
            if isinstance(node, ast.Call):
                api = self._phantom_api(node)
                if api:
                    cb = self._kwarg(node, "callback")
                    if isinstance(cb, ast.Name):
                        self.callback_targets.add(cb.id)
                elif isinstance(node.func, ast.Name):
                    self.called_functions.add(node.func.id)

    # -- module level ------------------------------------------------------

    def check_module(self):
        has_import = any(
            isinstance(n, ast.Import)
            and any(a.name == "phantom.rules" and a.asname == "phantom" for a in n.names)
            for n in ast.walk(self.tree))
        if not has_import and not self.is_custom_function:
            self.error(self.tree.body[0] if self.tree.body else ast.Module(),
                       "E001", "missing `import phantom.rules as phantom`")

        if self.is_custom_function:
            return

        if "on_start" not in self.functions:
            self.findings.append(Finding("error", "E002", 0, "no on_start(container) defined"))
        else:
            args = [a.arg for a in self.functions["on_start"].args.args]
            if args[:1] != ["container"]:
                self.error(self.functions["on_start"], "E002",
                           "on_start must take `container` as its first parameter")

        if "on_finish" not in self.functions:
            self.findings.append(Finding("error", "E003", 0, "no on_finish(container, summary) defined"))
        else:
            args = [a.arg for a in self.functions["on_finish"].args.args]
            if args[:2] != ["container", "summary"]:
                self.error(self.functions["on_finish"], "E003",
                           "on_finish must take (container, summary)")

        for node in self.tree.body:
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
            for target in targets:
                if not isinstance(target, ast.Name):
                    continue
                if target.id.isupper():
                    continue
                self.warn(node, "W004",
                          "module-level global `{}` is not preserved across callbacks; "
                          "pass state via handle= or phantom.save_object()".format(target.id))

    def check_reachability(self):
        if self.is_custom_function or "on_start" not in self.functions:
            return
        reached = self.callback_targets | self.called_functions | {"on_start", "on_finish"}
        for name, node in self.functions.items():
            if name in reached:
                continue
            self.warn(node, "W009",
                      "`{}` is never called and never used as a callback; it is dead code "
                      "the engine will never reach".format(name))

    # -- per-function ------------------------------------------------------

    def visit_FunctionDef(self, node):
        if node.name in self.callback_targets:
            self._check_callback_signature(node)
        if not self.is_custom_function and node.name not in ("on_start", "on_finish"):
            if node.name not in self.decorated and (
                    node.name in self.callback_targets or node.name in self.called_functions):
                self.warn(node, "W010",
                          "block `{}` has no @phantom.playbook_block() decorator; "
                          "the Visual Playbook Editor will not recognise it".format(node.name))
        self._check_act_guards(node)
        self._check_es_actions(node)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def _check_callback_signature(self, node):
        args = {a.arg for a in node.args.args} | {a.arg for a in node.args.kwonlyargs}
        required = CF_CALLBACK_KWARGS if self._is_cf_callback(node.name) else CALLBACK_KWARGS
        missing = required - args
        if missing and node.args.kwarg is None:
            self.error(node, "E005",
                       "callback `{}` cannot accept {}; the engine passes these by keyword".format(
                           node.name, ", ".join(sorted(missing))))
        elif missing:
            self.warn(node, "W013",
                      "callback `{}` only absorbs {} through **kwargs; name them explicitly".format(
                          node.name, ", ".join(sorted(missing))))

    def _is_cf_callback(self, name):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and self._phantom_api(node) == "custom_function":
                cb = self._kwarg(node, "callback")
                if isinstance(cb, ast.Name) and cb.id == name:
                    return True
        return False

    def _check_act_guards(self, node):
        guarded = set()
        for inner in ast.walk(node):
            if isinstance(inner, ast.If):
                for name in ast.walk(inner.test):
                    if isinstance(name, ast.Name):
                        guarded.add(name.id)
        for inner in ast.walk(node):
            if not isinstance(inner, ast.Call) or self._phantom_api(inner) != "act":
                continue
            params = self._kwarg(inner, "parameters")
            if isinstance(params, ast.Name) and params.id not in guarded:
                self.warn(inner, "W003",
                          "phantom.act() runs with `{}` unchecked; guard it with "
                          "`if {}:` so an empty list cannot produce a no-op run".format(
                              params.id, params.id))

    def _check_es_actions(self, node):
        for call in ast.walk(node):
            if not isinstance(call, ast.Call) or self._phantom_api(call) != "act":
                continue
            for entry in self._parameter_dicts(node, self._kwarg(call, "parameters")):
                for value in entry.values:
                    text = self._const_str(value)
                    if text and text.startswith("finding:"):
                        self.warn(value, "W020",
                                  "`{}` is passed as plain text; actions do not resolve datapaths. "
                                  "Read it with phantom.collect2() first (saving an ES playbook in "
                                  "the editor of an unpaired SOAR generates this)".format(text))
            action = self._const_str(call.args[0] if call.args else self._kwarg(call, "action"))
            assets_node = self._kwarg(call, "assets")
            if action is None or not isinstance(assets_node, (ast.List, ast.Tuple)):
                continue
            if ES_ASSET not in {self._const_str(item) for item in assets_node.elts}:
                if action in ES_REQUIRED and ES_ACTION_HINT.search(action):
                    self.warn(call, "W018",
                              "`{}` is an Enterprise Security action; its asset is "
                              "`{}`".format(action, ES_ASSET))
                continue
            if action in ES_RENAMED:
                self.warn(call, "W017",
                          "`{}` is the old Mission Control name; current ES connectors call it "
                          "`{}` and may have renamed its parameters".format(
                              action, ES_RENAMED[action]))
                continue
            required = ES_REQUIRED.get(action, set())
            for entry in self._parameter_dicts(node, self._kwarg(call, "parameters")):
                keys = [self._const_str(key) for key in entry.keys]
                if None in keys:
                    continue
                missing = required - set(keys)
                if missing:
                    self.warn(entry, "W019",
                              "`{}` is called without {}; every observed ES connector version "
                              "requires it".format(
                                  action, ", ".join("`{}`".format(m) for m in sorted(missing))))

    @staticmethod
    def _parameter_dicts(function, parameters):
        """Dict literals that end up in `parameters`, written inline or appended in this function."""
        values = [parameters]
        if isinstance(parameters, ast.Name):
            values = []
            for inner in ast.walk(function):
                if isinstance(inner, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == parameters.id for t in inner.targets):
                    values.append(inner.value)
                elif (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                      and inner.func.attr == "append" and isinstance(inner.func.value, ast.Name)
                      and inner.func.value.id == parameters.id):
                    values.extend(inner.args)
        dicts = []
        for value in values:
            items = value.elts if isinstance(value, (ast.List, ast.Tuple)) else [value]
            dicts.extend(item for item in items if isinstance(item, ast.Dict))
        return dicts

    # -- calls -------------------------------------------------------------

    def visit_Call(self, node):
        api = self._phantom_api(node)
        if api:
            self._check_phantom_call(node, api)
        else:
            func = node.func
            if isinstance(func, ast.Name) and func.id == "print":
                self.warn(node, "W005", "use phantom.debug() instead of print()")
            if isinstance(func, ast.Attribute) and func.attr == "sleep":
                self.warn(node, "W006",
                          "sleep() blocks an automation engine worker; use start_time= on "
                          "phantom.act() or a scheduled playbook")
        for arg in ast.walk(node):
            text = self._const_str(arg)
            if text:
                self._check_datapath(arg, text, node, api)
        self.generic_visit(node)

    def _check_phantom_call(self, node, api):
        if self.is_custom_function and api in ENGINE_ONLY_APIS:
            self.error(node, "E006",
                       "phantom.{}() is not available inside a custom function".format(api))

        if api in ("act", "custom_function", "playbook", "format", "decision", "prompt", "prompt2", "task"):
            name = self._kwarg(node, "name")
            literal = self._const_str(name) if name is not None else None
            inline_format = api == "format" and id(node) not in self.discarded_calls
            if name is None and not inline_format:
                self.warn(node, "W001",
                          "phantom.{}() has no name=; downstream datapaths need a stable "
                          "block name".format(api))
            elif literal:
                if literal in self.block_names:
                    self.error(node, "E007",
                               "block name `{}` is already used on line {}; names must be unique "
                               "across every block".format(literal, self.block_names[literal]))
                else:
                    self.block_names[literal] = node.lineno

        if api == "act":
            if not node.args and self._kwarg(node, "action") is None:
                self.error(node, "E008", "phantom.act() is missing the action name")
            if self._kwarg(node, "assets") is None and self._kwarg(node, "tags") is None:
                self.warn(node, "W002",
                          "phantom.act() without assets= or tags= runs on every asset that "
                          "supports the action")
            handle = self._kwarg(node, "handle")
            if handle is not None and isinstance(handle, (ast.Dict, ast.List)):
                self.warn(node, "W014", "handle= is capped at 4 KB; use phantom.save_object() "
                                        "for anything larger")

        if api == "decision":
            conditions = self._kwarg(node, "conditions")
            conditions_dps = self._kwarg(node, "conditions_dps")
            if conditions is not None and conditions_dps is None:
                self.warn(node, "W008",
                          "phantom.decision() has conditions but no conditions_dps; the Visual "
                          "Playbook Editor expects both with identical content")
            elif conditions is not None and conditions_dps is not None:
                if ast.dump(conditions) != ast.dump(conditions_dps):
                    self.warn(node, "W008",
                              "conditions and conditions_dps differ; the rendered graph will not "
                              "match what runs")

        if api in ("prompt", "prompt2") and self._kwarg(node, "respond_in_mins") is None:
            self.warn(node, "W015",
                      "phantom.{}() has no respond_in_mins; an approval gate needs an explicit "
                      "timeout".format(api))

    def _check_datapath(self, node, text, call, api):
        match = DATAPATH_ARTIFACT.match(text)
        if match and match.group("first") not in ARTIFACT_TOP_LEVEL:
            self.warn(node, "W007",
                      "datapath `{}` skips the cef layer; artifact fields live under "
                      "`artifact:*.cef.{}`".format(text, match.group("first")))
        if api == "collect2" and RESULT_HEADERLESS.match(text):
            self.warn(node, "W016",
                      "collect2 reads unprefixed `{}` ambiguously; prefix it with the block "
                      "name, e.g. `my_action_1:{}`".format(text, text))

    def visit_Assign(self, node):
        for target in node.targets:
            name = target.id if isinstance(target, ast.Name) else getattr(target, "attr", "")
            if name and SECRET_NAME.search(name) and self._const_str(node.value):
                self.warn(node, "W011",
                          "`{}` looks like a hardcoded credential; credentials belong in the "
                          "asset configuration".format(name))
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        if node.type is None:
            self.warn(node, "W012", "bare `except:` hides engine errors; catch Exception and "
                                    "log with phantom.error()")
        elif all(isinstance(stmt, ast.Pass) for stmt in node.body):
            self.warn(node, "W012", "silently swallowed exception; log it with phantom.error()")
        self.generic_visit(node)

    def run(self):
        self.collect()
        self.check_module()
        self.visit(self.tree)
        self.check_reachability()
        self.findings.sort(key=lambda f: (f.line, f.code))
        return self.findings


def validate_file(path, is_custom_function=False):
    with open(path, "r", encoding="utf-8") as handle:
        source = handle.read()
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        return [Finding("error", "E000", exc.lineno or 0, "syntax error: {}".format(exc.msg))]
    return PlaybookValidator(tree, source, is_custom_function).run()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--custom-function", action="store_true",
                        help="validate as a custom function rather than a playbook")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    report = {}
    errors = warnings = 0
    for path in args.paths:
        findings = validate_file(path, args.custom_function)
        report[path] = [f.as_dict() for f in findings]
        errors += sum(1 for f in findings if f.level == "error")
        warnings += sum(1 for f in findings if f.level == "warning")
        if not args.as_json:
            for finding in findings:
                print("{}:{}: {} {} {}".format(path, finding.line, finding.level.upper(),
                                               finding.code, finding.message))

    if args.as_json:
        print(json.dumps({"files": report, "errors": errors, "warnings": warnings}, indent=2))
    else:
        print("\n{} error(s), {} warning(s)".format(errors, warnings))

    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
