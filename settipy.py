import os
import sys


class Settipy:
    """Manage configuration settings across CLI flags, environment variables, and defaults."""

    def __init__(self):
        self.data = {}
        self.parsed = False
        self.print_at_startup = False
        self.data_type = {}
        self.messages = {}
        self.data_set = set()
        self.truthy = {"y", "yes", "true", ""}
        self.casters = {
            "str": self._to_str,
            "int": self._to_int,
            "bool": self._truthiness,
            "list": self._to_list,
            "dict": self._to_dict,
            "dict_list": self._to_dict_list,
        }
        self.list_sep = {}
        self.dict_seps = {}
        self.dict_list_seps = {}
        self.should_be_set = {}
        self.conditional_should = {}
        self.options = {}
        self.password_fields = {}

        self.test_mode = False

    def __getitem__(self, key):
        return self.data[key]

    def _to_str(self, v, flag):
        return str(v)

    def _to_int(self, v, flag):
        return int(v)

    def _to_list(self, v, flag):
        return v.split(self.list_sep[flag])

    def _to_dict(self, v, flag):
        item_sep, key_sep = self.dict_seps[flag]
        result = {}
        for item in v.split(item_sep):
            key, value = item.split(key_sep)
            result[key] = value
        return result

    def _to_dict_list(self, v, flag):
        item_sep, key_sep, sep = self.dict_list_seps[flag]
        result = {}
        for item in v.split(item_sep):
            key, values = item.split(key_sep)
            result[key] = values.split(sep)
        return result

    def _truthiness(self, v, flag):
        return str(v).lower() in self.truthy

    def _cast(self, v, flag):
        type_ = self.data_type[flag]
        return self.casters[type_](v, flag)

    def _set(self, flag_name, default, message, type_, should, should_if, options, password):
        self.data[flag_name] = default
        self.data_type[flag_name] = type_
        self.messages[flag_name] = message
        if should:
            self.should_be_set[flag_name] = default
        if options:
            opts = list(options)
            self.options[flag_name] = [x for i, x in enumerate(opts) if x not in opts[:i]]
        if password:
            self.password_fields[flag_name] = True
        if should_if:
            self.conditional_should[flag_name] = set(should_if)

    def set(self, flag_name, default, message, type_="str", should=False, should_if=tuple(), options=tuple(), password=False):
        self._set(flag_name, default, message, type_, should, should_if, options, password)

    def set_int(self, flag_name, default, message, should=False, should_if=tuple(), options=tuple(), password=False):
        self._set(flag_name, default, message, "int", should, should_if, options, password)

    def set_bool(self, flag_name, default, message, should=False, should_if=tuple(), options=tuple(), password=False):
        self._set(flag_name, default, message, "bool", should, should_if, options, password)

    def set_list(self, flag_name, default, message, sep=",", should=False, should_if=tuple(), options=tuple(), password=False):
        self.list_sep[flag_name] = sep
        self._set(flag_name, default, message, "list", should, should_if, options, password)

    def set_dict(self, flag_name, default, message, key_sep=":", item_sep=";", should=False, should_if=tuple(), options=tuple(), password=False):
        self.dict_seps[flag_name] = item_sep, key_sep
        self._set(flag_name, default, message, "dict", should, should_if, options, password)

    def set_dict_list(self, flag_name, default, message, sep=",", key_sep=":", item_sep=";", should=False, should_if=tuple(), options=tuple(), password=False):
        self.dict_list_seps[flag_name] = item_sep, key_sep, sep
        self._set(flag_name, default, message, "dict_list", should, should_if, options, password)

    def get(self, k):
        return self.data[k]

    def get_int(self, k: str) -> int:
        return self.data[k]

    def get_bool(self, k: str) -> bool:
        return self.data[k]

    def get_list(self, k: str) -> list:
        return self.data[k]

    def get_dict(self, k: str) -> dict:
        return self.data[k]

    def _get_env_var(self, flag):
        return os.environ.get(flag), flag in os.environ

    def _parse_cli(self, pos):
        pos += 1
        result = sys.argv[pos] if len(sys.argv) > pos else ""
        if result[:1] == "-":
            result = ""
        return result

    def _get_cli_var(self, flag):
        single = "-" + flag
        double = "--" + flag
        single_eq = single + "="
        double_eq = double + "="

        found = False
        value = None
        for idx in range(1, len(sys.argv)):
            arg = sys.argv[idx]
            if arg == single or arg == double:
                value = self._parse_cli(idx)
                found = True
            elif arg.startswith(double_eq):
                value = arg[len(double_eq):]
                found = True
            elif arg.startswith(single_eq):
                value = arg[len(single_eq):]
                found = True
        return value, found

    def _handle_env_vars(self):
        for flag in self.data.keys():
            value, found = self._get_env_var(flag)
            if found:
                self.data_set.add(flag)
                self.data[flag] = self._cast(value, flag)

    def _handle_cli_vars(self):
        for flag in self.data.keys():
            value, found = self._get_cli_var(flag)
            if found:
                self.data_set.add(flag)
                self.data[flag] = self._cast(value, flag)

    def _handle_help(self):
        if "--help" in sys.argv:
            print(f"usage of {sys.argv[0]}")
            for flag, default in self.data.items():
                type_, message = self.data_type[flag], self.messages[flag]
                print(f"\t-{flag} {type_} - default: {default}")
                print(f"\t\t{message}")
            sys.exit()

    def _handle_should(self):
        """Ensure all flags marked should=True were explicitly provided via env or CLI."""
        success = True
        if not self.should_be_set:
            return success

        for flag in self.should_be_set:
            if flag in self.data_set:
                continue
            success = False
            if not self.test_mode:
                message = self.messages[flag]
                print(f"flag: {flag} {message}: should be set")

        return success

    def _handle_conditional_should(self):
        """Ensure flags with should_if prerequisites are set whenever all prerequisites are set."""
        success = True
        if not self.conditional_should:
            return success

        for flag, value in self.conditional_should.items():
            if flag in self.data_set:
                continue
            if value.issubset(self.data_set):
                success = False
                if not self.test_mode:
                    print(f"flag: {flag} if one of the following flags are set then this flag must be set {value}")
        return success

    def _handle_options(self):
        success = True
        if not self.options:
            return success

        for flag, allowed_options in self.options.items():
            value = self.data[flag]
            if value not in allowed_options:
                success = False
                if not self.test_mode:
                    print(f"flag: {flag} {value}: is not part of allowed options {allowed_options}")
        return success

    def _handle_print(self):
        verbose_val, verbose_found = self._get_cli_var("settipy-verbose")
        cli_verbose = verbose_found and self._truthiness(verbose_val, "settipy-verbose")
        if self.print_at_startup or cli_verbose:
            print("starting {} with vars:".format(sys.argv[0]))
            for flag, value in self.data.items():
                if not self.password_fields.get(flag):
                    print(f"\t-{flag}: {value}")

    def _handle_clean(self):
        self.data_type = None
        self.messages = None
        self.data_set = None
        self.truthy = None
        self.casters = None
        self.list_sep = None
        self.dict_seps = None
        self.dict_list_seps = None
        self.should_be_set = None
        self.conditional_should = None
        self.options = None
        self.password_fields = None

    def parse(self, verbose: bool = False) -> None:
        if verbose:
            self.print_at_startup = True

        if self.parsed:
            raise Exception("There is a saying... If you're parsed you can't be parsed again")

        self._handle_help()
        self._handle_env_vars()
        self._handle_cli_vars()
        self._handle_print()

        should_ok = self._handle_should()
        conditional_ok = self._handle_conditional_should()
        options_ok = self._handle_options()
        if not (should_ok and conditional_ok and options_ok):
            if self.test_mode:
                raise Exception
            sys.exit(1)

        self._handle_clean()
        self.parsed = True


settipy = Settipy()
