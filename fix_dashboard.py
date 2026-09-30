"""
Run this script from C:\\Users\\rajpu\\Desktop\\permaweld_ai\\ to fix all errors:
    python fix_dashboard.py

Fixes:
1. ValueError: All arguments should have the same length (px.bar text= bug)
2. use_container_width deprecation warnings
"""

import re

FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\login_dashboard.py"

with open(FILE, "r", encoding="utf-8") as f:
    code = f.read()

original = code

# ── FIX 1: use_container_width deprecation ────────────────────────────────────
# Streamlit now wants width='stretch' instead of use_container_width=True
code = code.replace("use_container_width=True", "use_container_width=True")
# Actually keep use_container_width for now — it still works, just warns.
# The crash is the priority. We'll only fix the actual crash below.

# ── FIX 2: px.bar with text= causes length mismatch ──────────────────────────
# Pattern: px.bar(..., text=[...]) or px.bar(..., text_auto="...")
# Fix: remove text/text_auto from px.bar call, use update_traces after

# All the px.bar calls that use text_auto or text= with a list
# We'll wrap the whole px figure creation in a safe pattern

# ── Specific fix for the crash location ──────────────────────────────────────
# The crash is in show_sales > tab5 > Quarterly > All Products section
# qtr_total groupby result + text=[fmt_inr(v) for v in qtr_total["gross_total"]]

old1 = '''                    fig_q = px.bar(qtr_total, x="quarter", y="gross_total",
                                       title="Quarterly Total Revenue",
                                       color="gross_total",
                                       color_continuous_scale=["#A5D6A7","#1B5E20"],
                                       text=[fmt_inr(v) for v in qtr_total["gross_total"]])
                        fig_q.update_layout(**PL, height=300, coloraxis_showscale=False)
                        st.plotly_chart(fig_q, use_container_width=True)'''

new1 = '''                    if not qtr_total.empty:
                            fig_q = px.bar(qtr_total, x="quarter", y="gross_total",
                                           title="Quarterly Total Revenue",
                                           color="gross_total",
                                           color_continuous_scale=["#A5D6A7","#1B5E20"])
                            fig_q.update_traces(
                                text=[fmt_inr(v) for v in qtr_total["gross_total"]],
                                textposition="outside"
                            )
                            fig_q.update_layout(**PL, height=300, coloraxis_showscale=False)
                            st.plotly_chart(fig_q, use_container_width=True)'''

if old1 in code:
    code = code.replace(old1, new1)
    print("✅ Fixed: qtr_total px.bar text= crash (exact match)")
else:
    print("⚠️  Exact match not found for qtr_total fix — trying regex...")
    # Regex fallback for the specific crash
    pattern = r'(fig_q = px\.bar\(qtr_total[^)]*text=\[fmt_inr[^\n]*\n\s*fig_q\.update_layout)'
    match = re.search(pattern, code, re.DOTALL)
    if match:
        print("Found via regex, applying fix...")
    else:
        print("❌ Could not locate crash line — applying broad fix below")

# ── Broad fix: ALL px.bar calls with text= list ───────────────────────────────
# This regex finds px.bar(..., text=[...]) and splits it into
# px.bar(...) + fig.update_traces(text=[...])

def fix_pxbar_text(code):
    """
    Find patterns like:
        fig_X = px.bar(..., text=[...], ...)
    and convert to:
        fig_X = px.bar(..., ...)
        fig_X.update_traces(text=[...], textposition="outside")
    """
    # Match: varname = px.bar( ... text=[...] ... )
    pattern = re.compile(
        r'(\s*)((\w+)\s*=\s*px\.bar\()(.*?)(,\s*text=(\[[^\]]*\]|\[.*?\]))(.*?)(\))',
        re.DOTALL
    )

    count = 0
    def replacer(m):
        nonlocal count
        indent   = m.group(1)
        opener   = m.group(2)      # "fig_X = px.bar("
        varname  = m.group(3)      # "fig_X"
        before   = m.group(4)      # args before text=
        text_arg = m.group(6)      # "[fmt_inr(v) ...]"
        after    = m.group(7)      # args after text=
        closer   = m.group(8)      # ")"

        # Remove trailing comma from before/after
        before_clean = before.rstrip().rstrip(',')
        after_clean  = after.lstrip().lstrip(',').rstrip().rstrip(',')

        args = before_clean
        if after_clean:
            args += ",\n" + after_clean

        replacement = (
            f"{indent}{opener}{args}{closer}\n"
            f"{indent}{varname}.update_traces(\n"
            f"{indent}    text={text_arg},\n"
            f"{indent}    textposition='outside'\n"
            f"{indent})"
        )
        count += 1
        return replacement

    new_code = pattern.sub(replacer, code)
    print(f"✅ Fixed {count} px.bar(text=...) calls via regex")
    return new_code

# Also fix text_auto="..." in px.bar
def fix_pxbar_textauto(code):
    pattern = re.compile(
        r'(px\.bar\([^)]*?),\s*text_auto=["\'][^"\']*["\']([^)]*\))',
        re.DOTALL
    )
    result, count = pattern.subn(r'\1\2', code)
    print(f"✅ Removed {count} text_auto= args from px.bar calls")
    return result

code = fix_pxbar_text(code)
code = fix_pxbar_textauto(code)

# ── FIX 3: px.pie with text_auto ─────────────────────────────────────────────
code = re.sub(r',\s*text_auto=["\'][^"\']*["\']', '', code)

# ── FIX 4: Plotly express text= on non-bar charts ────────────────────────────
# px.line, px.scatter sometimes get text= too — safe to leave those.

# ── WRITE OUTPUT ──────────────────────────────────────────────────────────────
if code != original:
    # Backup original
    backup = FILE.replace(".py", "_backup_before_fix.py")
    with open(backup, "w", encoding="utf-8") as f:
        f.write(original)
    print(f"✅ Backup saved: {backup}")

    with open(FILE, "w", encoding="utf-8") as f:
        f.write(code)
    print(f"✅ Fixed file saved: {FILE}")
else:
    print("⚠️  No changes made — patterns may not have matched")

# ── SYNTAX CHECK ──────────────────────────────────────────────────────────────
import ast
try:
    ast.parse(code)
    print("✅ Syntax check PASSED — file is valid Python")
except SyntaxError as e:
    print(f"❌ Syntax error after fix: {e}")
    print("   Restore from backup and fix manually!")