% SPDX-FileCopyrightText: 2026 e-editiones
% SPDX-License-Identifier: CC0-1.0
%
% A Karl Barth volume for LuaLaTeX, set like the printed Gesamtausgabe of the
% Theologischer Verlag Zürich: a 150 × 225 mm book in EB Garamond with
% old-style figures, centred heads (chapter number, chapter title in spaced
% capitals, section title, pericope), justified paragraphs with indent, page
% numbers at the foot of the outer margin.
%
% The notes come in two series, each a footnote apparatus of its own: first
% the text-critical apparatus (a, b …; a note on a range of text is labelled
% a–a), then the editors' commentary (1, 2 …). odd/monograph.odd writes them as
% \kbnoteT / \kbnoteTrange and \kbnoteC, each with the marker the source gives
% it. The page breaks of the Gesamtausgabe are a | in the text and the page
% number in the outer margin.
%
% Adapted from the template of the Karl Barth-Gesamtausgabe's own opm project.
% Needs EB Garamond (https://github.com/octaviopardo/EBGaramond12, fonts/otf)
% for the book's look; without it, it falls back to Latin Modern.

[% include "opm_latex_metadata.tex" %]
\documentclass[
  fontsize=11pt,
  paper=150mm:225mm,
  twoside,
  open=right,
  parskip=false,
  headings=small,
  toc=flat,
  numbers=noenddot,
]{scrbook}

\areaset[5mm]{106mm}{163mm}

% ── Fonts and language ─────────────────────────────────────────────────────

\usepackage{fontspec}
\IfFontExistsTF{EB Garamond}{%
  \setmainfont{EB Garamond}[
    Numbers={OldStyle,Proportional},
    UprightFont=*,
    ItalicFont=* Italic,
    BoldFont=* SemiBold,
    BoldItalicFont=* SemiBold Italic,
  ]%
}{%
  \PackageWarningNoLine{book}{EB Garamond is not installed; falling back to
    Latin Modern}%
}

\usepackage{polyglossia}
\setdefaultlanguage[spelling=new]{german}

\usepackage{microtype}

\linespread{1.08}
\setlength{\parindent}{1em}
\widowpenalty=3000
\clubpenalty=3000
\brokenpenalty=2000
\emergencystretch=1.5em
\frenchspacing

% Emphasis inside italic text stays italic, as in the book.
\renewcommand{\emph}[1]{\textit{#1}}
% A note in bold or italic text may hold paragraphs of its own, which
% \textbf and \textit do not allow.
\renewcommand{\textbf}[1]{{\bfseries #1}}
\renewcommand{\textit}[1]{{\itshape #1\ifhmode\/\fi}}

% ── Notes ──────────────────────────────────────────────────────────────────

% opm's notes: the footnote series (bigfoot, or manyfoot when the PDF is
% tagged), \labellednote and \marginnote. Its series B stays empty, as
% \labellednote is redefined below. Order of declaration is the order on the page.
[% include "opm_latex_notes.tex" %]
\DeclareNewFootnote{T}   % text-critical apparatus: a, b …
\DeclareNewFootnote{C}   % editors' commentary: 1, 2 …

% No rules: the series are told apart by the space between them.
\renewcommand{\footnoterule}{}
\makeatletter
\def\extrafootnoterule{}
\makeatother
\setlength{\skip\footinsT}{1\baselineskip plus 4pt minus 2pt}
\setlength{\skip\footinsC}{1\baselineskip plus 4pt minus 2pt}

% A note: its paragraph indented, the marker raised, the following lines
% flush with the text.
\deffootnote[1.6em]{0pt}{1em}{\textsuperscript{\thefootnotemark}\hspace{0.35em}}
\deffootnotemark{\textsuperscript{\thefootnotemark}}
\setkomafont{footnote}{\footnotesize}
\setlength{\footnotesep}{0pt}

\newcommand{\kbfnmark}[1]{\textsuperscript{\normalfont #1}}

% A note inside a note (a text-critical note in the commentary, say) leaves
% only its marker there; its text is queued and goes into its own series
% right after the outer note, so every series stays in the order of its
% markers. The marker sits on the word before it, even where the source has a
% line break between the two.
\makeatletter
\let\kb@queue\@empty
\newif\ifkb@innote
\newcommand{\kb@note}[3]{% series, marker, text
  \ifhmode\unskip\fi
  \ifkb@innote
    \kbfnmark{#2}%
    \g@addto@macro\kb@queue{\kb@notetext{#1}{#2}{#3}}%
  \else
    \begingroup\kb@innotetrue
    \csname Footnote#1\endcsname{#2}{#3}%
    \endgroup
    \kb@flush
  \fi}
\newcommand{\kb@notetext}[3]{%
  \begingroup\kb@innotetrue
  \csname Footnotetext#1\endcsname{#2}{#3}%
  \endgroup}
\newcommand{\kb@flush}{%
  \ifx\kb@queue\@empty\else
    \let\kb@pending\kb@queue
    \global\let\kb@queue\@empty
    \kb@pending
    \expandafter\kb@flush
  \fi}
\newcommand{\kbnoteT}[2]{\kb@note{T}{#1}{#2}}
\newcommand{\kbnoteC}[2]{\kb@note{C}{#1}{#2}}
% A text-critical note on a range: the letter at its start (\kbrangestart)
% and end, the note labelled "a–a".
\newcommand{\kbrangestart}[1]{\kbfnmark{#1}}
\newcommand{\kbnoteTrange}[2]{%
  \ifhmode\unskip\fi
  \kbfnmark{#1}%
  \ifkb@innote
    \g@addto@macro\kb@queue{\kb@notetext{T}{#1–#1}{#2}}%
  \else
    \kb@notetext{T}{#1–#1}{#2}\kb@flush
  \fi}
\makeatother

% A note with its own marker that opm's output writes goes to the commentary.
\renewcommand{\labellednote}[2]{\FootnoteC{#1}{#2}}

% ── Page breaks of the Gesamtausgabe: | in the text, 45 in the margin ──────

\newcommand{\kbpagenumber}[1]{%
  \ifinner\else\marginpar{\footnotesize\normalfont\upshape #1}\fi}
% A break between words, one inside a word, one without a | (where the source
% asks for none, or the break opens a division).
\newcommand{\kbpb}[1]{\unskip\,|\,\kbpagenumber{#1}\ignorespaces}
\newcommand{\kbpbinword}[1]{|\kbpagenumber{#1}}
\newcommand{\kbpage}[1]{\kbpagenumber{#1}}
\setlength{\marginparsep}{4mm}
\setlength{\marginparwidth}{12mm}

% ── Page style ─────────────────────────────────────────────────────────────

\usepackage[automark]{scrlayer-scrpage}
\clearpairofpagestyles
\ofoot*{\pagemark}
\setkomafont{pagenumber}{\normalfont}
\setlength{\footskip}{2.4\baselineskip}
\pagestyle{scrheadings}

% ── Heads ──────────────────────────────────────────────────────────────────

\setkomafont{disposition}{\normalfont}
\renewcommand*{\raggedchapter}{\centering}
\RedeclareSectionCommand[
  beforeskip=4\baselineskip,
  afterskip=2.5\baselineskip,
  font=\Large,
]{chapter}
\renewcommand*{\chapterpagestyle}{scrheadings}

\makeatletter
% A half title on a page of its own: "An die Römer".
\newcommand{\kbhalftitle}[2]{%
  \cleardoublepage
  \thispagestyle{empty}%
  \phantomsection\addcontentsline{toc}{chapter}{#1}%
  \vspace*{0.3\textheight}%
  {\centering\LARGE #2\par}%
  \cleardoublepage}

% A chapter: "1. Kapitel" over "EINGANG".
\newcommand{\kbchapter}[3]{%
  \clearpage
  \vspace*{2\baselineskip}%
  \phantomsection\addcontentsline{toc}{section}{#1}%
  {\centering\Large #2\par\nopagebreak\vspace{0.35\baselineskip}%
   \large\addfontfeature{LetterSpace=6}#3\par}%
  \nobreak\vspace{0.5\baselineskip}\@afterheading}

% A part of a chapter, in the voice of a chapter title: "DIE NACHT".
\newcommand{\kbpart}[2]{%
  \par\addvspace{2.5\baselineskip}%
  \phantomsection\addcontentsline{toc}{section}{#1}%
  {\centering\large\addfontfeature{LetterSpace=6}#2\par}%
  \nobreak\vspace{0.5\baselineskip}\@afterheading}

% A section: "Der Verfasser an die Leser" (small capitals in the source).
% Right below a chapter head it follows closely; elsewhere it has room above.
\newcommand{\kbsection}[2]{%
  \par\if@nobreak\vspace{0.3\baselineskip}\else\addvspace{2\baselineskip}\fi
  \phantomsection\addcontentsline{toc}{subsection}{#1}%
  {\centering\large #2\par}%
  \nobreak\vspace{0.3\baselineskip}\@afterheading}

% The pericope under a section: "1,1–7".
\newcommand{\kbpericope}[1]{%
  {\centering\large #1\par}%
  \nobreak\vspace{0.6\baselineskip}\@afterheading}
\makeatother

% ── Quotations set off from the text ───────────────────────────────────────

\newenvironment{kbquote}
  {\list{}{\leftmargin=2em\rightmargin=0pt\topsep=0.4\baselineskip
           \partopsep=0pt\parsep=0pt\itemsep=0pt}%
   \item\relax\parindent=0pt}
  {\endlist}

% ── The rest of what opm's output uses; hyperref last ──────────────────────

\PassOptionsToPackage{hyperfootnotes=false,bookmarksnumbered=false}{hyperref}
[% include "opm_latex_base.tex" %]
\hypersetup{pdfauthor={[[ $context?author ]]},pdftitle={[[ ($context?metadata?title?*, '')[1] ]]}}
\usepackage{bookmark}
% The source's page breaks are handled above (\kbpb).
\renewcommand{\sourcepage}[1]{}

\setcounter{secnumdepth}{-1}
\setcounter{tocdepth}{1}
\renewcaptionname{german}{\contentsname}{Inhalt}

[[ $context?odd_latex ]]

\begin{document}

% ── Title page and contents ────────────────────────────────────────────────
\begin{titlepage}
  \centering
  \vspace*{0.18\textheight}
  {\large\addfontfeature{LetterSpace=12}\MakeUppercase{[[ $context?author ]]}\par}
  \vspace{2.5\baselineskip}
  {\Huge [[ ($context?metadata?title?*, '')[1] ]]\par}
  \vfill
  {\itshape [[ $context?site_name ]]\par}
\end{titlepage}
\tableofcontents

[[ $context?content_latex ]]
\end{document}
