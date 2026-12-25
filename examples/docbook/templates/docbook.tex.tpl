% DocBook handbook for LuaLaTeX, close to templates/docbook.typ.tpl: a title
% page with the abstract, a table of contents, numbered sections, running
% heads, code on a grey ground, notes as callouts with an orange bar, and the
% GUI elements (guilabel, guibutton, guimenuitem) styled as in the web view.
% Override via [transform.latex] template in opm.toml or --template.
%
% Needs only what TeX Live basic has: KOMA-Script, geometry, microtype,
% listings.
[% include "opm_latex_metadata.tex" %]
\documentclass[11pt,a4paper,titlepage,parskip=half-]{scrartcl}
\usepackage[a4paper,inner=2.5cm,outer=2.5cm,top=2.8cm,bottom=2.8cm]{geometry}

[% include "opm_latex_defaults.tex" %]

\usepackage{polyglossia}
\setdefaultlanguage{english}
\usepackage{microtype}
\usepackage{listings}
\usepackage{scrlayer-scrpage}

% ── Colours of the web view ─────────────────────────────────────────────────
% Orange is the one highlight; headings are a warm near-black, and links a
% darker shade of the orange, dark enough to read as running text.
\definecolor{opmink}{HTML}{2B2622}      % title, headings
\definecolor{opmaccent}{HTML}{A35A00}   % links, GUI labels
\definecolor{opmnote}{HTML}{D07F00}     % the bar of a note
\definecolor{opmnotebg}{HTML}{FFF6E8}
\definecolor{opmcodebg}{HTML}{F4F5F7}
\definecolor{opmcoderule}{HTML}{C9CDD3}
\hypersetup{colorlinks, linkcolor=opmink, urlcolor=opmaccent,
  filecolor=opmaccent, runcolor=opmaccent, citecolor=opmink,
  pdftitle={[[ ($context?metadata?title?*, '')[1] ]]}}

% ── Sections: numbered to the second level, listed in the contents ──────────
\setcounter{secnumdepth}{2}
\setcounter{tocdepth}{2}
\setkomafont{disposition}{\normalfont\sffamily\bfseries}
\setkomafont{section}{\Large\color{opmink}}
\setkomafont{subsection}{\color{opmink}}
% Section numbers in the highlight colour.
\renewcommand*{\sectionformat}{\textcolor{opmnote}{\thesection}\autodot\enskip}
\renewcommand*{\subsectionformat}{\textcolor{opmnote}{\thesubsection}\autodot\enskip}

% ── Running heads: the section left, the page right; none on the first page
% of the text, which already shows its title. ───────────────────────────────
\pagestyle{scrheadings}
\clearpairofpagestyles
\automark[subsection]{section}
\ihead{\small\sffamily\headmark}
\ohead{\small\sffamily\pagemark}
\cfoot[\small\sffamily\pagemark]{}
\setkomafont{pageheadfoot}{\normalfont}
\KOMAoptions{headsepline=0.4pt}

% ── Code (programlisting): opm writes verbatim, set here with listings on a
% grey ground, long lines wrapped. ──────────────────────────────────────────
\lstset{
  basicstyle=\ttfamily\footnotesize,
  backgroundcolor=\color{opmcodebg},
  frame=leftline, framerule=2pt, rulecolor=\color{opmcoderule},
  xleftmargin=6pt, framexleftmargin=6pt, framesep=6pt,
  aboveskip=0.8\baselineskip, belowskip=0.6\baselineskip,
  breaklines, breakatwhitespace=false,
  postbreak=\mbox{\textcolor{opmcoderule}{$\hookrightarrow$}\space},
  columns=fullflexible, keepspaces, showstringspaces=false,
  extendedchars, literate={…}{{\ldots}}1 {ä}{{\"a}}1 {ö}{{\"o}}1 {ü}{{\"u}}1,
}
\let\verbatim\relax
\let\endverbatim\relax
\lstnewenvironment{verbatim}{}{}

% ── Notes: a callout with an orange bar on a light ground. It does not break
% across pages; DocBook notes are a few lines long. ─────────────────────────
\renewenvironment{callout}[1]{%
  \par\addvspace{0.6\baselineskip}\noindent
  \begin{tabular}{@{}!{\color{opmnote}\vrule width 3pt}@{\hspace{0.8em}}
      >{\columncolor{opmnotebg}}p{\dimexpr\linewidth-3pt-1.6em\relax}@{\hspace{0.8em}}}
  \rule{0pt}{1.4em}{\sffamily\bfseries\color{opmnote}\ifx\relax#1\relax Note\else #1\fi}\par
}{%
  \par\vspace{0.3em}
  \end{tabular}\par\addvspace{0.6\baselineskip}}

% ── GUI elements, as in the web view ────────────────────────────────────────
\newcommand{\guilabel}[1]{\textcolor{opmaccent}{#1}}
\newcommand{\guibutton}[1]{\fbox{\footnotesize\sffamily #1}}
\newcommand{\guimenuitem}[1]{\colorbox{opmnotebg}{#1}}
\setlength{\fboxsep}{1.5pt}

[[ $context?odd_latex ]]

\begin{document}

% ── Title page ──────────────────────────────────────────────────────────────
\begin{titlepage}
  \sffamily
  \vspace*{0.22\textheight}
[% if exists($context?metadata?genre?*) %]  {\large\color{opmnote}\MakeUppercase{[[ ($context?metadata?genre?*)[1] ]]}\par}
  \vspace{0.8em}
[% endif %]  {\Huge\bfseries\color{opmink} [[ ($context?metadata?title?*, 'Untitled')[1] ]]\par}
  \vspace{1em}
  {\color{opmnote}\rule{0.25\linewidth}{2pt}\par}
  \vspace{1.5em}
  {\Large [[ string-join($context?metadata?authors?*, ', ') ]]\par}
[% if exists($context?metadata?abstract?*) %]  \vspace{3em}
  \begin{minipage}{0.75\linewidth}\rmfamily\large
    [[ ($context?metadata?abstract?*)[1] ]]
  \end{minipage}
[% endif %]  \vfill
\end{titlepage}

\tableofcontents
\clearpage

[[ $context?content_latex ]]
\end{document}
