"""Keep the MyHDL response pipe readable until VVP has flushed its trace."""
import importlib
import os
import sys

import myhdl


class CheckedSimulation(myhdl.Simulation):
    def _finalize(self):
        # MyHDL 0.11.51 closes the read end of the response pipe before
        # signaling EOF on the command pipe. A concurrent final write can
        # otherwise kill VVP with SIGPIPE before it closes the LXT stream.
        # Hold a duplicate reader through MyHDL's own close/wait sequence.
        children = [co._child for co in self._cosims]
        keepalive = [os.dup(co._rt) for co in self._cosims]
        try:
            super()._finalize()
        finally:
            for fd in keepalive:
                os.close(fd)
        for child in children:
            if child.returncode != 0:
                raise RuntimeError(f"VVP exited with status {child.returncode}")
            print("VVP clean exit 0")


def execute(name):
    if myhdl.__version__ != "0.11.51":
        raise RuntimeError("Expected MyHDL 0.11.51")
    suite = importlib.import_module(name)
    if suite.Simulation is not myhdl.Simulation:
        raise RuntimeError("Unexpected simulation class")
    suite.Simulation = CheckedSimulation
    suite.test_bench()


if __name__ == "__main__":
    execute(sys.argv[1])
