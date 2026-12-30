# Repository graph

The graph links a repository to its files, their symbols and the files they import. It is stored in the normal database and comes only from the code analysis.

It is used for the diagram under Code, and to find files that depend on a changed file. Answers do not search the graph as a whole, so "Graph-RAG" in older documents says more than the code does.

Links between issues, pull requests and releases are found by references such as "#12", by dates and by similar text, when a question needs them.
