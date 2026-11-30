% A Serafin letter for LuaLaTeX: the Latin transcription and the Polish
% translation side by side, sentence by sentence, with reledmac/reledpar.
% The ODD's latex models write the reledpar structure (Leftside, Rightside,
% \pstart … \pend per seg); this template loads the packages and decides how
% the notes look.
% Needs reledmac, reledpar (with xargs, xstring) and, for Polish under
% LuaLaTeX, luavlna. TeX Live basic has none of them:
%   sudo tlmgr install reledmac reledpar xargs xstring luavlna hyphen-latin
\documentclass[11pt,a4paper]{scrartcl}
\usepackage[a4paper,inner=2cm,outer=2cm,top=2.4cm,bottom=2.2cm]{geometry}

\usepackage{polyglossia}
\setdefaultlanguage{polish}
\setotherlanguage{latin}

% reledmac replaces bigfoot, so only opm_latex_base.tex is included, after it.
\usepackage{reledmac}
\usepackage{reledpar}
[% include "opm_latex_base.tex" %]

% The columns are narrow: let TeX stretch the spaces of a line rather than
% let a word run into the gutter, which it does whenever it cannot hyphenate
% (no Latin patterns installed, see the README).
\setlength{\emergencystretch}{3em}
\tolerance=2000

% Line numbers every fifth line, on both sides.
\firstlinenum{5}
\linenumincrement{5}
\firstlinenumR{5}
\linenumincrementR{5}
\setRlineflag{}

% Text-critical notes (TEI note n="a", b, …): the letter in the text, the
% note in apparatus A with its line number.
\Xlemmaseparator[A]{}
\Xinplaceoflemmaseparator[A]{0.5em}
\newcommand{\labellednote}[2]{%
  \textsuperscript{#1}\edtext{}{\lemma{#1)}\Afootnote{#2}}}

% Commentary (TEI note n="1", 2, …) is written as \footnoteA by the ODD:
% reledmac's numbered footnotes, which work inside numbered text.

% Margin notes, as ledsidenotes beside the numbered line.
\newcommand{\marginnote}[1]{\ledsidenote{\footnotesize #1}}

% Sections are not numbered, as in most editions.
\setcounter{secnumdepth}{0}

[[ $context?odd_latex ]]
[% if exists($context?metadata?title?*) %]\title{[[ ($context?metadata?title?*)[1] ]]}
\author{[[ string-join($context?metadata?authors?*, ' \and ') ]]}
\date{}
[% endif %]
\begin{document}
[% if exists($context?metadata?title?*) %]\maketitle
[% endif %]
[[ $context?content_latex ]]
\end{document}
