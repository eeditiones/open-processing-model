# ODD graph

`opm odd graph` draws your ODD as an interactive page. It shows every element
spec with its models, which models are inherited, which can never fire, and how
content travels from one model to the next. Where [ODD coverage](coverage.md)
gives you tables, the graph lets you follow the processing model with the mouse.

## Drawing a graph

Run the command in your project directory:

```bash
opm odd graph --preview
```

opm opens the graph in your browser. To keep it, write it to a file instead:

```bash
opm odd graph                    # writes odd-graph.html
opm odd graph -o barth.html      # another file name (add --preview to open it)
```

The file needs no server, so you can keep it or send it to a colleague.

What goes into the graph depends on whether you give it documents:

```bash
opm odd graph --no-corpus              # the ODD alone
opm odd graph data/                    # the ODD, measured on your documents
opm odd graph                          # uses ./data when it exists
opm odd graph -d odd/my.odd -o my.html # another ODD, another file name
```

With the ODD alone, opm can only see what the ODD says. With documents, it
also runs them through the ODD, exactly as `opm odd coverage` does, and records
which models fired and which model's output ended up inside which.

## Reading the page

The page opens on an **overview**. Each box is an element spec; an arrow from
`div` to `head` means some model of `div` hands content to `head`. Inherited
specs are grey, and specs that never occur in your documents have a dashed
border. Use the list on the left, or type into the search box, to find a spec.

Click a box to **focus** on it. The spec now opens up and shows its models in
the order the ODD declares them, inside their `modelGrp` or `modelSequence`.
Each model shows its number, its behaviour, its predicate, and how often it
fired. "↳ content" means the model processes the element's own content. Around
the spec you see the specs that hand content to it (left) and those it hands
content to (right). Click any of them to move on, and use **Back** to return.

Click a model to see its details on the right: the full predicate, every
parameter, its description, and which models its output contained.

## What the arrows mean

The arrows depend on whether you passed documents.

With documents, the arrows are solid and show what actually happened: which
models ran inside which, and how often. They only cover what those documents
contain.

Without documents, opm can only read the ODD. When a parameter selects
elements with a plain path, such as `<param name="content" value="head"/>` or
`.//note`, opm draws a dashed arrow to that element's spec, labelled with the
parameter's name. More complex expressions are not guessed at.

At first, only the specs declared in your own ODD are shown. Tick "inherited
specs" at the top to add the ones your ODD inherits.

In the list on the left, the number after each spec is how often that element
occurs in your documents, whether or not one of its models fired.

## Colours and warnings

A model with a red dashed border can **never fire**, whatever the documents
contain: an earlier model without a predicate always wins. A model with an
orange border **never fired** on your documents although its element occurs;
check its predicate, or whether it only applies in a `$parameters` mode you did
not pass (`-p mode=…`). The same marks appear as dots in the list on the left.
Elements for which your ODD has no rule at all, that is no `elementSpec` with
a model for this output, appear under "Elements without a rule". opm falls back
to processing their content.

`--channel` draws the models for another output, for example
`--channel print`, and `--json` prints the graph data instead of the page.
