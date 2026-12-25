% SPDX-FileCopyrightText: 2026 e-editiones
% SPDX-License-Identifier: CC0-1.0
%
% An Escher letter for LuaLaTeX, in the edited reading of the web page:
% running text with the alignment of the manuscript (dateline and signature to
% the right, opener and closer as written), deletions left out, underlining in
% italics. The transcriber's remarks ("verschnörkelt", "am linken
% Seitenrand:") stand in the margin beside their line, with the pages of the
% letter; the commentary is set as footnotes.
%
% odd/escher.odd writes the parts of the letter as environments (dateline,
% opener, closer, signature, postscript), each paragraph as one per alignment
% (paraindent, paraleft, paracenter, pararight), and a page of the letter as
% \letterpage. This template defines them.
% Set in EB Garamond when it is installed, else in Latin Modern.

[% include "opm_latex_metadata.tex" %]
\documentclass[11pt,a4paper,parskip=false]{scrartcl}
\usepackage[a4paper,left=2.4cm,right=5.4cm,top=2.6cm,bottom=2.6cm,
  marginparwidth=3.4cm,marginparsep=0.9em]{geometry}

[% include "opm_latex_defaults.tex" %]

\IfFontExistsTF{EB Garamond}{%
  \setmainfont{EB Garamond}[Numbers={OldStyle,Proportional}]%
}{}

\usepackage{polyglossia}
\setdefaultlanguage{german}

\usepackage{scrlayer-scrpage}
\definecolor{inkmuted}{gray}{0.35}
\definecolor{inkfaint}{gray}{0.5}

\setlength{\parindent}{1.5em}
\setlength{\parskip}{0.3em plus 0.1em}
\linespread{1.08}
\frenchspacing
\emergencystretch=1.5em

% The commentary.
\setkomafont{footnote}{\footnotesize}
\deffootnote[1.2em]{1.2em}{1em}{\textsuperscript{\thefootnotemark}\hspace{0.3em}}

% The transcriber's remarks: in the margin, small and in italics.
\renewcommand{\marginnote}[1]{%
  \marginpar{\raggedright\footnotesize\itshape\leavevmode\color{inkmuted}#1}}

% A page of the letter: a bar in the text, its number in the margin.
\newcommand{\letterpage}[1]{%
  \unskip\ {\color{inkfaint}|}\ \marginpar{\raggedright\footnotesize\leavevmode\color{inkmuted}[#1]}\ignorespaces}

% Paragraphs, by their @rend.
\newenvironment{paraindent}{\par}{\par}
\newenvironment{paraleft}{\par\noindent\ignorespaces}{\par}
\newenvironment{paracenter}{\par\centering}{\par}
\newenvironment{pararight}{\par\raggedleft}{\par}

% The parts of the letter.
\newenvironment{dateline}{\par}{\par\bigskip}
\newenvironment{opener}{\par}{\par\medskip}
\newenvironment{closer}{\par\medskip}{\par}
\newenvironment{signature}{\par}{\par}
\newenvironment{postscript}{\par\vspace{2\baselineskip}}{\par}

\setcounter{secnumdepth}{0}

[[ $context?odd_latex ]]

% Running heads from the second page on: the title and the letter number.
\pagestyle{scrheadings}
\clearpairofpagestyles
\ihead{\footnotesize\itshape\color{inkmuted}[[ ($context?metadata?title?*)[1] ]]}
\ohead{\footnotesize\color{inkmuted}[[ ($context?metadata?letter_id?*)[1] ]]}
\cfoot*{\footnotesize\color{inkmuted}\pagemark}

\hypersetup{pdftitle={[[ ($context?metadata?title?*)[1] ]]}}

\begin{document}
\thispagestyle{plain.scrheadings}

% Letter head: title, number and shelfmark, keywords.
\begin{flushleft}
  {\fontsize{17pt}{21pt}\selectfont [[ ($context?metadata?title?*)[1] ]]\par}
  \smallskip
  {\small\color{inkmuted}[[ ($context?metadata?letter_id?*)[1] ]]\enspace|\enspace [[ ($context?metadata?shelfmark?*)[1] ]]\par
[% if normalize-space(string(($context?metadata?keywords?*)[1])) != '' %]  Schlagwörter: [[ ($context?metadata?keywords?*)[1] ]]\par
[% endif %]  }
  \medskip
  {\color{inkfaint}\rule{\linewidth}{0.4pt}}
\end{flushleft}
\bigskip

[[ $context?content_latex ]]
\end{document}
