% JATS journal article for LuaLaTeX, in the look of an arXiv preprint and of
% templates/article.typ.tpl: rules above and below the title, the authors with
% ORCID badges, the citation line, a centred abstract. Override via
% [transform.latex] template in opm.toml or --template.
%
% Needs only what TeX Live basic has: KOMA-Script, geometry, microtype, tikz.
%
% The front matter does not print in the flow: the ODD's output="latex"
% metadata models collect it, already escaped for LaTeX, into
% $context?metadata, and the title block below sets it.
[% include "opm_latex_metadata.tex" %]
\documentclass[11pt,a4paper]{scrartcl}
\usepackage[a4paper,margin=2.5cm]{geometry}

[% include "opm_latex_defaults.tex" %]
% An article's notes are short: keep each one on a single page.
\interfootnotelinepenalty=10000

\usepackage{polyglossia}
\setdefaultlanguage{english}
\usepackage{microtype}
\usepackage{tikz}
\usepackage{scrlayer-scrpage}

% Links in a muted blue instead of hidden: in a preprint they are part of
% the reading.
\definecolor{opmlink}{HTML}{1F4E9C}
\hypersetup{colorlinks, linkcolor=opmlink, urlcolor=opmlink, citecolor=opmlink,
  pdftitle={[[ ($context?metadata?title?*, '')[1] ]]}}

% Headings: bold serif, unnumbered, as in the Typst output.
\setkomafont{disposition}{\normalfont\bfseries}
\setkomafont{section}{\Large}
\setkomafont{subsection}{\large}
\setcounter{secnumdepth}{0}
\RedeclareSectionCommand[beforeskip=-1.8\baselineskip, afterskip=0.6\baselineskip]{section}

% Footnotes hang from their number.
\deffootnote{1.5em}{1em}{\makebox[1.5em][l]{\thefootnotemark}}

% Running head from page two: the short citation left, the page number right.
\pagestyle{scrheadings}
\clearpairofpagestyles
\ihead{\small\itshape [[ ($context?metadata?authors?*)[1] ]][% if count($context?metadata?authors?*) gt 1 %] et al.[% endif %]: [[ ($context?metadata?title?*, '')[1] ]]}
\ohead{\small\pagemark}
\setkomafont{pageheadfoot}{\normalfont}
\KOMAoptions{headsepline=0.4pt}

% The ORCID badge: a green disc with "iD", linked to the record.
\newcommand{\orcidbadge}[1]{%
  \href{https://orcid.org/#1}{\raisebox{-0.15ex}{\tikz{%
    \fill[fill={rgb,255:red,166;green,206;blue,57}] (0,0) circle (0.55em);
    \node[white, font=\sffamily\bfseries\fontsize{5.5}{5.5}\selectfont] at (0,0) {iD};}}}}

[[ $context?odd_latex ]]

[# A DOI or licence URL as a link target: the metadata is escaped for running
   text, and \href wants the characters as they are. #]
[% let $url = function($value) {
  replace(replace(replace(string($value), '\_', '_', 'q'), '\&', '&', 'q'), '\textasciitilde{}', '~', 'q')
} %]
[% let $journal = string(($context?metadata?journal?*)[1]) %]
[% let $volume = string(($context?metadata?volume?*)[1]) %]
[% let $elocation = string(($context?metadata?elocation?*)[1]) %]
[% let $date = string(($context?metadata?date?*)[1]) %]
[% let $doi = string(($context?metadata?doi?*)[1]) %]
[% let $license = string(($context?metadata?license?*)[1]) %]
% The licence goes in the foot of the first page, where journals print it.
[% if $license %]\ifoot[\scriptsize Licence: \url{[[ $url($license) ]]}]{}
[% endif %]\ofoot[\small\pagemark]{}
\begin{document}
\thispagestyle{plain.scrheadings}

% ── Title block ─────────────────────────────────────────────────────────────
\begin{center}
  \rule{\linewidth}{3pt}\par\vspace{0.9em}
  {\LARGE\bfseries [[ ($context?metadata?title?*, 'Untitled')[1] ]]\par}
  \vspace{0.6em}\rule{\linewidth}{0.8pt}\par
  \vspace{1.6em}
  % One box per author, side by side. (No blank lines here: they would
  % stack the boxes.)
  [% for $record in $context?metadata?author_records?* %][% let $p = tokenize($record, '\|') %]%
  \begin{minipage}[t]{0.45\linewidth}\centering
    {\bfseries [[ $p[1] ]]}[% if $p[4] %]\,\orcidbadge{[[ $p[4] ]]}[% endif %]\\
[% if $p[3] %]    {\small [[ $p[3] ]]}\\
[% endif %][% if $p[2] %]    {\small\ttfamily\href{mailto:[[ $url($p[2]) ]]}{[[ $p[2] ]]}}
[% endif %]  \end{minipage}\hfil
  [% endlet %][% endfor %]%
  \par\vspace{1.4em}
  {\small [% if $journal %]\emph{[[ $journal ]]}[% endif %][% if $volume %] [[ $volume ]][% endif %][% if $date %] ([[ $date ]])[% endif %][% if $elocation %], article [[ $elocation ]][% endif %][% if $doi %]\quad·\quad\href{https://doi.org/[[ $url($doi) ]]}{doi:[[ $doi ]]}[% endif %]\par}
\end{center}

[% if exists($context?metadata?abstract?*) %]
\begin{center}
  {\bfseries Abstract}
\end{center}
\begin{quote}\small
  [[ ($context?metadata?abstract?*)[1] ]]
\end{quote}
\vspace{1em}
[% endif %]

% ── Article ─────────────────────────────────────────────────────────────────
[[ $context?content_latex ]]

\end{document}
[% endlet %]
[% endlet %]
[% endlet %]
[% endlet %]
[% endlet %]
[% endlet %]
[% endlet %]
