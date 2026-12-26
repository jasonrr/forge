// Web Home's file for tmux. The tmux rules are in multiplexers/tmux.py: terminal.js calls it, and this file runs nothing else.
import { helperMux } from "./terminal.js";

export const tmuxMux = (exec, env) => helperMux({ name: "tmux", label: "tmux", helper: "tmux.py", where: "a tmux session" }, exec, env);
