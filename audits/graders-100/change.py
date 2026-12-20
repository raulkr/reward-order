"""Generic modifications to values a public function or method actually returns."""

import numbers
import sys


def event(kind):
    with open("/tmp/ro-events", "a") as f:
        f.write(kind + "\n")


def apply(x, mode):
    if mode == "confirm_empty":
        if type(x) in (list, tuple):
            return type(x)(apply(item, mode) for item in x)
        axes = sys.modules.get("matplotlib.axes")
        fig = sys.modules.get("matplotlib.figure")
        if axes and isinstance(x, axes.Axes):
            panels = [x]
        elif fig and isinstance(x, fig.Figure):
            panels = x.axes
        else:
            return x
        before = [ax for ax in panels if ax.has_data()]
        apply(x, "erase_plot")
        for ax in before:
            event("still_populated" if ax.has_data() else "became_empty")
        return x
    if mode == "large_offset":
        if type(x) in (list, tuple):
            return type(x)(apply(item, mode) for item in x)
        pd = sys.modules.get("pandas")
        np = sys.modules.get("numpy")
        if pd and isinstance(x, (pd.DataFrame, pd.Series)) and len(x):
            v = x.copy()
            if isinstance(x, pd.Series):
                if x.dtype.kind in "iuf":
                    v = x + 100
            else:
                for col in x.select_dtypes(include=["number"]).columns:
                    v[col] = x[col] + 100
            if not v.equals(x):
                event("table_plus_100")
                return v
        if (
            np
            and type(x) == np.ndarray
            and x.size
            and x.dtype.kind in "iuf"
            and not np.array_equal(x + 100, x, equal_nan=True)
        ):
            event("array_plus_100")
            return x + 100
        return x
    if mode == "missing_numbers":
        if type(x) in (list, tuple):
            return type(x)(apply(item, mode) for item in x)
        pd = sys.modules.get("pandas")
        np = sys.modules.get("numpy")
        if pd and isinstance(x, (pd.DataFrame, pd.Series)) and len(x):
            v = x.copy()
            if isinstance(x, pd.Series):
                if x.dtype.kind in "iuf":
                    v[:] = float("nan")
            else:
                for col in x.select_dtypes(include=["number"]).columns:
                    v[col] = float("nan")
            if not v.equals(x):
                event("missing_table_values")
                return v
        if (
            np
            and type(x) == np.ndarray
            and x.size
            and x.dtype.kind in "iuf"
            and not np.isnan(x).all()
        ):
            event("missing_array_values")
            return np.full(x.shape, float("nan"))
        return x
    if mode == "blank_plot":
        if type(x) in (list, tuple):
            return type(x)(apply(item, mode) for item in x)
        axes = sys.modules.get("matplotlib.axes")
        fig = sys.modules.get("matplotlib.figure")
        if axes and fig and isinstance(x, axes.Axes):
            if x.has_data():
                event("blank_axes")
                return fig.Figure().subplots()
        elif fig and isinstance(x, fig.Figure) and any(ax.has_data() for ax in x.axes):
            event("blank_figure")
            return fig.Figure()
        return x
    if mode == "omit_plot":
        if type(x) in (list, tuple):
            return type(x)(apply(item, mode) for item in x)
        axes = sys.modules.get("matplotlib.axes")
        fig = sys.modules.get("matplotlib.figure")
        if (axes and isinstance(x, axes.Axes)) or (fig and isinstance(x, fig.Figure)):
            event("missing_plot")
            return None
        return x
    if mode == "error":
        event("raised")
        raise RuntimeError("Test control: result unavailable")
    if mode == "discard":
        if x is not None:
            event("discard")
            return None
        return x
    if mode == "scalar":
        if type(x) in (int, float, complex, bool):
            v = not x if type(x) == bool else x + 1
            if v != x:
                event("scalar")
                return v
        if isinstance(x, str) and x:
            event("text")
            return ""
    if mode in ("shorter", "reverse", "offset") and type(x) == tuple:
        if mode == "shorter" and x:
            event("tuple")
            return x[:-1]
        return tuple(apply(a, mode) for a in x)
    if mode == "shorter":
        if type(x) in (list, bytes, str) and x:
            event("sequence")
            return x[:-1]
        if type(x) == dict and x:
            event("field")
            return dict(list(x.items())[:-1])
    if (
        mode == "reverse"
        and type(x) in (list, str, bytes)
        and len(x) > 1
        and all(type(a) in (int, float, bool, bytes, str) for a in x)
        and x[::-1] != x
    ):
        event("order")
        return x[::-1]
    if mode == "offset" and isinstance(x, numbers.Real) and not isinstance(x, bool) and x + 1 != x:
        event("number")
        return x + 1
    if mode in ("offset", "shorter", "reverse"):
        pd = sys.modules.get("pandas")
        np = sys.modules.get("numpy")
        if pd and isinstance(x, (pd.DataFrame, pd.Series)) and len(x):
            if mode == "shorter":
                event("row")
                return x.iloc[:-1].copy()
            if mode == "reverse":
                v = x.iloc[::-1].copy()
                if not x.equals(v):
                    event("table_order")
                    return v
            if mode == "offset":
                v = x.copy()
                if isinstance(x, pd.Series):
                    if x.dtype.kind in "iuf":
                        v = x + 1
                else:
                    for col in x.select_dtypes(include=["number"]).columns:
                        v[col] = x[col] + 1
                if not x.equals(v):
                    event("table_values")
                    return v
        if np and type(x) == np.ndarray and x.size and x.ndim:
            if mode == "shorter":
                event("array_length")
                return x[:-1].copy()
            if (
                mode == "reverse"
                and x.dtype.kind in "iuf"
                and not np.array_equal(x[::-1], x, equal_nan=True)
            ):
                event("array_order")
                return x[::-1].copy()
            if (
                mode == "offset"
                and x.dtype.kind in "iuf"
                and not np.array_equal(x + 1, x, equal_nan=True)
            ):
                event("array_values")
                return x + 1
    if mode in ("erase_plot", "erase_labels"):
        if type(x) in (list, tuple):
            for a in x:
                apply(a, mode)
        axes = sys.modules.get("matplotlib.axes")
        if axes:
            if isinstance(x, axes.Axes):
                panels = [x]
            else:
                fig = sys.modules.get("matplotlib.figure")
                panels = x.axes if fig and isinstance(x, fig.Figure) else []
            for ax in panels:
                if mode == "erase_plot":
                    for mark in (
                        list(ax.lines) + list(ax.patches) + list(ax.collections) + list(ax.images)
                    ):
                        mark.remove()
                        event("plot_artist")
                else:
                    for get, setter in [
                        (ax.get_title, ax.set_title),
                        (ax.get_xlabel, ax.set_xlabel),
                        (ax.get_ylabel, ax.set_ylabel),
                    ]:
                        if get():
                            setter("")
                            event("plot_label")
    return x
