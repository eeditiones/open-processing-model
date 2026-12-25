% SPDX-FileCopyrightText: 2026 e-editiones
% SPDX-License-Identifier: CC0-1.0
%
% Reading edition of a First Folio play for LuaLaTeX, the LaTeX twin of
% book.typ.tpl: through-line numbers in the left margin, small-caps speech
% prefixes, centred act and scene headings, and a running head carrying the
% short title, the page number and the act and scene.
%
% odd/shakespeare.odd writes an act as \section and a scene as \subsection;
% both are redefined below. Speech prefixes, stage directions and the Folio's
% own scene heading arrive as the ODD's rendition macros (\speaker, \stage …),
% which this template restyles after they are defined.

[% include "opm_latex_metadata.tex" %]
\documentclass[fontsize=10.5pt, parskip=false]{scrartcl}

\usepackage[
  paperwidth=6.75in, paperheight=9.75in,
  left=1.45in, right=1in, top=1.05in, bottom=0.95in,
  headsep=0.22in, marginparwidth=0.6in, marginparsep=0.15in,
]{geometry}

[% include "opm_latex_defaults.tex" %]

\usepackage{polyglossia}
\setdefaultlanguage{english}

% ── Page: running head with a rule under it ───────────────────────────────
\usepackage[headsepline=1.1pt]{scrlayer-scrpage}
\clearpairofpagestyles
\setkomafont{pageheadfoot}{\normalfont}
\setkomafont{pagenumber}{\normalfont}
\ihead{\pagemark}
\chead{\itshape [[ ($context?short_title[. != ''], ($context?metadata?title?*)[1])[1] ]]}
\ohead{\fontsize{7.5pt}{9pt}\selectfont\textsc{\rightmark}}
\pagestyle{scrheadings}

% ── Text ──────────────────────────────────────────────────────────────────
% Hanging indent gives verse and prose the same turn-under the Folger uses.
% Every line is set in by 1.4em and the first one taken back out: lineno
% bypasses \everypar and the paragraph hooks, so \hangindent cannot be used.
% \centering and \raggedleft reset both, which suits headings and stage
% directions.
\setlength{\parskip}{0pt}
\linespread{1.05}
\raggedright
\setlength{\leftskip}{1.4em}
\setlength{\parindent}{-1.4em}

% A page of the Folio: its number in the outer margin, small and grey.
\renewcommand{\sourcepage}[1]{%
  \ifinner\else\marginpar{\fontsize{7pt}{8pt}\selectfont\color{black!55}#1}\fi}

% ── Line numbers ──────────────────────────────────────────────────────────
% lineno numbers typeset lines, so a wrapped turn-under counts like any other
% line, every nth one printed. Headings and stage directions are left out.
\usepackage[left]{lineno}
\newcommand{\opmlinestep}{[[ ($context?line_number_every[. != 0], 5)[1] ]]}
\modulolinenumbers[\opmlinestep]
\setlength{\linenumbersep}{1.5em}
\renewcommand{\linenumberfont}{\normalfont\fontsize{7pt}{7pt}\selectfont\color{black!55}}

% ── Headings ──────────────────────────────────────────────────────────────
% Out of the line count: \nolinenumbers before, \linenumbers after. The act
% heading gets the Folger's rule; the scene sets the running head.
\makeatletter
\let\opm@act\@empty
\RenewDocumentCommand{\section}{s o m}{%
  \par\nolinenumbers
  \addvspace{2.4em}%
  \phantomsection\addcontentsline{toc}{section}{#3}%
  \gdef\opm@act{#3}%
  {\centering\fontsize{12.6pt}{15pt}\selectfont\bfseries\itshape #3\par}%
  \nobreak\vspace{0.35em}%
  {\leftskip=0pt\noindent\rule{\linewidth}{1.4pt}\par}%
  \nobreak\vspace{1.4em}%
  \linenumbers\@afterheading}
\RenewDocumentCommand{\subsection}{s o m}{%
  \par\nolinenumbers
  \addvspace{1.5em}%
  \phantomsection\addcontentsline{toc}{subsection}{#3}%
  \markright{\opm@act. #3}%
  {\centering #3\par}%
  \nobreak\vspace{0.9em}%
  \linenumbers\@afterheading}

% A centred or right-aligned block outside the line count.
\newcommand{\opm@unnumbered}[4]{% align, size/colour, before, after
  \par\nolinenumbers\addvspace{#3}%
  {#1#2\itshape #4\par}%
  \addvspace{#3}\linenumbers}
\makeatother

[[ $context?odd_latex ]]

% ── The ODD's rendition macros, restyled ──────────────────────────────────
\makeatletter
% Small caps, not italic: the Folio marks speech prefixes with @rend="italic",
% which arrives as \emph, so that is unwound first.
\renewcommand{\speaker}[1]{%
  {\let\emph\@firstofone\textsc{#1}}\hspace{0.9em}\ignorespaces}
% Stage directions: right-aligned where the Folio has them so, else centred.
\renewcommand{\stage}[1]{\opm@unnumbered{\raggedleft}{}{0.9em}{#1}}
\renewcommand{\stageB}[1]{\opm@unnumbered{\centering}{}{0.9em}{#1}}
\renewcommand{\stageC}[1]{\opm@unnumbered{\centering}{}{0.9em}{#1}}
% The Folio's own scene heading ("Actus primus, Scena prima."), kept under the
% editorial one as a witness to the copy text.
\renewcommand{\head}[1]{%
  \nobreak\vspace{-0.6em}%
  \opm@unnumbered{\centering}{\small\color{black!65}}{0pt}{#1}%
  \nobreak\vspace{1.2em}\@afterheading}
\renewcommand{\headB}{\head}
\makeatother

\hypersetup{
  pdftitle={[[ ($context?short_title[. != ''], ($context?metadata?title?*)[1])[1] ]]},
  pdfauthor={[[ ($context?metadata?authors?*)[1] ]]},
}

\begin{document}

% ── Title page ────────────────────────────────────────────────────────────
\begin{titlepage}
  \centering
  \vspace*{\fill}
  {\fontsize{22pt}{27pt}\selectfont\itshape [[ ($context?short_title[. != ''], ($context?metadata?title?*)[1])[1] ]]\par}
  \vspace{1.2em}
  \rule{0.45\textwidth}{0.8pt}\par
  \vspace{1.2em}
  {\large [[ ($context?metadata?authors?*)[1] ]]\par}
  \vspace{3em}
  {\small\color{black!70}[[ ($context?metadata?title?*)[1] ]]\par}
[% if $context?source_note != '' %]  \vspace{1.4em}
  {\small\color{black!70}[[ $context?source_note ]]\par}
[% endif %]  \vspace*{\fill}
  \vspace*{\fill}
\end{titlepage}

\thispagestyle{empty}
\linenumbers

[[ $context?content_latex ]]
\end{document}
