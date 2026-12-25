% opm default LaTeX document, for LuaLaTeX.
% Use your own with [transform.latex] template in opm.toml, or --template.
[% include "opm_latex_metadata.tex" %]
\documentclass[11pt]{[[ ($parameters?class, 'scrartcl')[1] ]]}

[% include "opm_latex_defaults.tex" %]

\usepackage{polyglossia}
\setdefaultlanguage{[[ ($parameters?language, 'english')[1] ]]}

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
