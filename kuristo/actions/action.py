from abc import ABC, abstractmethod

from kuristo.context import Context
from kuristo.utils import interpolate_str


class Action(ABC):
    """
    Base class for job action
    """

    def __init__(self, name, context: Context | None, **kwargs) -> None:
        self._cwd = kwargs.get("working_dir", None)
        if self._cwd is None and context is not None:
            self._cwd = getattr(context, "working_directory", None)
        self._id = kwargs.get("id", None)
        if name is None:
            self._name = ""
        else:
            if context is None:
                self._name = name
            else:
                self._name = interpolate_str(name, context.vars)
        self._output = None
        self._context = context
        self._timeout_minutes = kwargs.get("timeout_minutes", 60)
        self._continue_on_error = kwargs.get("continue_on_error", False)

    @property
    def name(self):
        """
        Return action name
        """
        return self._name

    @property
    def id(self):
        """
        Return action ID
        """
        return self._id

    @property
    def num_cores(self) -> int:
        """
        Return number of cores needed to run this action
        """
        return 1

    @property
    def output(self):
        """
        Return output of the action
        """
        if self._output:
            return self._output
        else:
            return ""

    @output.setter
    def output(self, out):
        """
        Set action's output
        """
        if isinstance(out, str):
            self._output = out
        elif isinstance(out, bytes):
            self._output = out.decode()
        else:
            self._output = str(out)

    @property
    def timeout_minutes(self):
        """
        Return timeout in minutes
        """
        return self._timeout_minutes

    @property
    def context(self):
        """
        Return context
        """
        return self._context

    @property
    def working_directory(self) -> str | None:
        """
        Return working directory
        """
        return self._cwd

    @property
    def continue_on_error(self):
        """
        Return flag indicating if action was marked with `continue-on-error`
        """
        return self._continue_on_error

    @abstractmethod
    def run(self) -> int:
        """
        Place to put the actions's code

        Derived classes implement this method
        """
        pass
