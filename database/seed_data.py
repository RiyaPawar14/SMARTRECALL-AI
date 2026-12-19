"""
Idempotent database seeding for the student-only SmartRecall AI platform.
Creates the 3 engineering subjects (DBMS, Data Structures, Artificial Intelligence),
20 foundational & advanced concepts, prerequisite dependency links, 100 curated MCQs
(standard + recovery practice questions), and demo student accounts.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database import db


SUBJECTS_DATA = [
    ("DBMS", "Database Management Systems: relational design, SQL querying, normalization, and transactions.", "🗄️"),
    ("Data Structures", "Core linear and non-linear data structures for efficient storage, search, and traversal.", "🌳"),
    ("Artificial Intelligence", "Foundations of Python, statistics, probability, and supervised machine learning.", "🤖"),
]

# (subject_name, concept_name, description, learning_explanation, difficulty_level, estimated_minutes)
CONCEPTS_DATA: List[Tuple[str, str, str, str, float, int]] = [
    # DBMS (7 concepts)
    (
        "DBMS",
        "Database Fundamentals",
        "Core concepts of relational databases, tables, schemas, primary keys, and foreign keys.",
        "A Relational Database Management System (RDBMS) organizes data into tables (relations) consisting of rows (tuples) and columns (attributes). A **Primary Key** uniquely identifies every row in a table (cannot be NULL), while a **Foreign Key** creates a referential link to a Primary Key in another table to enforce referential integrity.",
        0.78,
        15,
    ),
    (
        "DBMS",
        "SQL Basics",
        "Writing SELECT, WHERE, GROUP BY, HAVING, and ORDER BY queries to retrieve and aggregate data.",
        "SQL queries follow a logical execution order: `FROM` -> `WHERE` (filters individual rows before grouping) -> `GROUP BY` -> `HAVING` (filters aggregated groups) -> `SELECT` -> `ORDER BY`. Remember: `WHERE` cannot reference aggregate functions like `COUNT()` or `AVG()`; use `HAVING` for group-level filters.",
        0.74,
        20,
    ),
    (
        "DBMS",
        "Joins",
        "Combining rows across multiple related tables using INNER, LEFT, RIGHT, and FULL OUTER JOINs.",
        "An **INNER JOIN** returns only rows with matching keys in both tables. A **LEFT JOIN** preserves every row from the left table and fills unmatched right columns with `NULL`. Always specify explicit `ON` join conditions to avoid accidental Cartesian products (`CROSS JOIN`).",
        0.64,
        25,
    ),
    (
        "DBMS",
        "Functional Dependencies",
        "Attribute determination rules (X -> Y), closures, and candidate key identification.",
        "A **Functional Dependency** `X -> Y` means that for any two tuples agreeing on attribute set `X`, they must also agree on `Y`. Computing the **attribute closure** `X+` helps determine whether `X` is a **superkey** (if `X+` contains all attributes of the relation) and derive minimal **candidate keys**.",
        0.58,
        25,
    ),
    (
        "DBMS",
        "Normalization",
        "Eliminating redundancy and update anomalies via 1NF, 2NF, 3NF, and BCNF.",
        "Normalization removes insertion, update, and deletion anomalies: **1NF** requires atomic values; **2NF** removes partial dependencies on a composite key; **3NF** removes transitive dependencies of non-prime attributes; **BCNF** requires every non-trivial functional dependency `X -> Y` to have a superkey `X`.",
        0.56,
        30,
    ),
    (
        "DBMS",
        "Transactions",
        "Ensuring reliable concurrent execution through ACID properties and isolation levels.",
        "A database transaction is an atomic unit of work satisfying **ACID**: **Atomicity** (all-or-nothing via commit/rollback), **Consistency** (valid state transitions), **Isolation** (concurrent transactions do not corrupt each other), and **Durability** (committed changes survive crashes via write-ahead logging).",
        0.62,
        25,
    ),
    (
        "DBMS",
        "Indexing",
        "Speeding up query lookups using B+ Trees, hash indexes, and clustered vs non-clustered indexes.",
        "An index is an auxiliary data structure (typically a balanced **B+ Tree**) that maps search keys to row pointers, reducing lookup cost from `O(N)` full-table scans to `O(log N)`. Indexes speed up `SELECT` and `WHERE` queries but add overhead to `INSERT`, `UPDATE`, and `DELETE` operations.",
        0.63,
        20,
    ),
    # Data Structures (7 concepts)
    (
        "Data Structures",
        "Arrays",
        "Contiguous memory storage, O(1) random indexing, and resizing/insertion trade-offs.",
        "An **Array** stores elements in contiguous memory locations, giving `O(1)` constant-time random access by index (`base + i * size`). However, inserting or deleting in the middle requires shifting elements (`O(N)`), and static arrays have fixed capacity unless resized dynamically.",
        0.80,
        15,
    ),
    (
        "Data Structures",
        "Linked Lists",
        "Dynamic node-based sequences using pointers for O(1) head insertions and sequential traversal.",
        "A **Linked List** consists of nodes holding data and a `next` pointer (plus `prev` in doubly linked lists). Unlike arrays, linked lists do not require contiguous memory and allow `O(1)` insertion/deletion when given a node reference, at the cost of `O(N)` sequential search.",
        0.72,
        20,
    ),
    (
        "Data Structures",
        "Stacks",
        "LIFO (Last-In, First-Out) discipline, push/pop operations, call stacks, and expression evaluation.",
        "A **Stack** follows **LIFO** (Last-In, First-Out): elements are pushed and popped exclusively at the top in `O(1)` time. Core applications include function call stacks, undo mechanisms, balanced-parentheses checking, and postfix expression evaluation.",
        0.76,
        15,
    ),
    (
        "Data Structures",
        "Queues",
        "FIFO (First-In, First-Out) discipline, circular buffers, and breadth-first task scheduling.",
        "A **Queue** follows **FIFO** (First-In, First-Out): new items enter at the rear (`enqueue`) and leave from the front (`dequeue`) in `O(1)` time. Circular array implementations avoid wasted space, and queues power CPU scheduling and Breadth-First Search (BFS).",
        0.74,
        15,
    ),
    (
        "Data Structures",
        "Trees",
        "Hierarchical node structures, root/leaf terminology, height, and DFS/BFS traversals.",
        "A **Tree** is a connected acyclic graph with a single root. Every node has zero or more children. Key traversals include **Preorder** (Root-Left-Right), **Inorder** (Left-Root-Right), **Postorder** (Left-Right-Root), and **Level-Order** (BFS using a queue).",
        0.65,
        25,
    ),
    (
        "Data Structures",
        "Binary Search Trees",
        "Ordered binary trees enabling O(log N) average search, insertion, and sorted inorder traversal.",
        "In a **Binary Search Tree (BST)**, every node's left subtree contains keys strictly smaller than the node, and the right subtree contains keys larger. **Inorder traversal** of a BST always yields keys in sorted ascending order. Unbalanced BSTs degrade to `O(N)` worst-case.",
        0.60,
        25,
    ),
    (
        "Data Structures",
        "Graphs",
        "Vertices, edges, adjacency lists vs matrices, BFS, DFS, and shortest-path foundations.",
        "A **Graph** `G = (V, E)` models pairwise relationships. Sparse graphs are efficiently stored with **Adjacency Lists** (`O(V + E)` space). **BFS** uses a queue to find shortest paths in unweighted graphs, while **DFS** uses a stack/recursion to detect cycles and explore connected components.",
        0.55,
        30,
    ),
    # Artificial Intelligence (6 concepts)
    (
        "Artificial Intelligence",
        "Python Fundamentals",
        "Core Python syntax, lists, dictionaries, functions, list comprehensions, and control flow.",
        "Python relies on indentation for block structure and provides expressive built-in collections: **lists** (mutable sequences), **tuples** (immutable), **sets** (unique elements), and **dictionaries** (`O(1)` average key-value lookup). List comprehensions offer concise data transformation.",
        0.82,
        15,
    ),
    (
        "Artificial Intelligence",
        "Statistics",
        "Measures of central tendency, variance, standard deviation, and correlation.",
        "**Mean** captures the arithmetic average (sensitive to outliers), while **Median** captures the middle value (robust to skew). **Variance** and **Standard Deviation** measure spread around the mean, and **Correlation** quantifies linear co-movement between `-1` and `+1`.",
        0.73,
        20,
    ),
    (
        "Artificial Intelligence",
        "Probability",
        "Conditional probability, independence, Bayes' theorem, and expected values.",
        "**Conditional probability** `P(A | B) = P(A and B) / P(B)` measures the likelihood of `A` given `B` occurred. **Bayes' Theorem** updates prior belief `P(H)` using likelihood `P(E | H)`: `P(H | E) = P(E | H) * P(H) / P(E)`.",
        0.63,
        25,
    ),
    (
        "Artificial Intelligence",
        "Machine Learning",
        "Train/test splitting, overfitting vs underfitting, bias-variance trade-off, and generalization.",
        "Machine Learning learns patterns from data to generalize to unseen examples. **Overfitting** happens when a model memorizes training noise (low train error, high test error); **Underfitting** occurs when a model is too simple. Always isolate test data before scaling or feature selection to prevent data leakage.",
        0.67,
        25,
    ),
    (
        "Artificial Intelligence",
        "Supervised Learning",
        "Learning input-to-label mappings for regression and classification with labeled datasets.",
        "In **Supervised Learning**, training pairs `(X, y)` guide the model to minimize a loss function comparing predictions to ground-truth labels `y`. Continuous targets use **Regression** (evaluated via RMSE/MAE), whereas discrete category targets use **Classification**.",
        0.70,
        20,
    ),
    (
        "Artificial Intelligence",
        "Classification",
        "Decision trees, Random Forests, Logistic Regression, precision/recall, F1, and ROC-AUC.",
        "**Logistic Regression** outputs calibrated probabilities via the sigmoid function, while **Random Forest** aggregates an ensemble of decision trees trained on bootstrapped samples and feature subsets to reduce variance. On imbalanced data, inspect **Precision**, **Recall**, **F1-Score**, and **ROC-AUC** rather than accuracy alone.",
        0.62,
        25,
    ),
]

# Prerequisite edges: (concept_name, prerequisite_concept_name)
DEPENDENCIES_DATA: List[Tuple[str, str]] = [
    # DBMS
    ("SQL Basics", "Database Fundamentals"),
    ("Joins", "SQL Basics"),
    ("Functional Dependencies", "Database Fundamentals"),
    ("Normalization", "Functional Dependencies"),
    ("Transactions", "SQL Basics"),
    ("Indexing", "Database Fundamentals"),
    ("Indexing", "SQL Basics"),
    # Data Structures
    ("Linked Lists", "Arrays"),
    ("Stacks", "Arrays"),
    ("Stacks", "Linked Lists"),
    ("Queues", "Arrays"),
    ("Queues", "Linked Lists"),
    ("Trees", "Linked Lists"),
    ("Binary Search Trees", "Trees"),
    ("Graphs", "Trees"),
    ("Graphs", "Queues"),
    ("Graphs", "Stacks"),
    # Artificial Intelligence
    ("Statistics", "Python Fundamentals"),
    ("Probability", "Statistics"),
    ("Machine Learning", "Python Fundamentals"),
    ("Machine Learning", "Probability"),
    ("Supervised Learning", "Machine Learning"),
    ("Classification", "Supervised Learning"),
]

# Questions per concept: 5 per concept (3 standard + 2 recovery) = 100 curated questions
# Format: concept_name -> list of (question_text, A, B, C, D, correct_opt, explanation, difficulty, is_recovery)
QUESTIONS_BANK: Dict[str, List[Tuple[str, str, str, str, str, str, str, str, int]]] = {
    "Database Fundamentals": [
        ("Which property must hold for every Primary Key in a relational table?", "It can contain duplicate values", "It uniquely identifies each row and cannot be NULL", "It must always be a text string", "It can reference multiple tables automatically", "B", "A Primary Key enforces entity integrity: every value must be unique and non-NULL.", "Easy", 0),
        ("What is the main purpose of a Foreign Key constraint?", "Encrypting table columns", "Maintaining referential integrity between two tables", "Sorting rows alphabetically", "Removing duplicate columns", "B", "A Foreign Key ensures values match an existing Primary Key (or are NULL) in the referenced table.", "Easy", 0),
        ("In relational terminology, what is a single row of a table called?", "Attribute", "Domain", "Tuple", "Schema", "C", "Rows are tuples, columns are attributes, and the table structure is the schema.", "Medium", 0),
        ("If Table Orders has a foreign key `customer_id` referencing `Customers(id)`, what happens if you try to insert an order with a non-existent `customer_id`?", "It succeeds silently", "The DBMS rejects it due to referential integrity violation", "It creates a new customer automatically", "It converts the value to 0", "B", "Referential integrity prevents orphan child records referencing missing parent keys.", "Easy", 1),
        ("Can a table have more than one Candidate Key?", "No, only one column can ever be unique", "Yes, though only one is chosen as the Primary Key", "Only if there are no foreign keys", "Only in NoSQL databases", "B", "A table can have multiple minimal superkeys (candidate keys), and one is designated as the Primary Key.", "Medium", 1),
    ],
    "SQL Basics": [
        ("Which SQL clause filters groups created by GROUP BY?", "WHERE", "ORDER BY", "HAVING", "DISTINCT", "C", "WHERE filters individual rows before grouping, whereas HAVING filters aggregated groups.", "Easy", 0),
        ("What is the logical execution order of SELECT, FROM, WHERE, and GROUP BY?", "SELECT -> FROM -> WHERE -> GROUP BY", "FROM -> WHERE -> GROUP BY -> SELECT", "WHERE -> FROM -> SELECT -> GROUP BY", "FROM -> SELECT -> WHERE -> GROUP BY", "B", "SQL logically evaluates FROM first, then WHERE, then GROUP BY, and finally projects columns in SELECT.", "Medium", 0),
        ("Which SQL keyword removes duplicate rows from a query result?", "UNIQUE", "SINGLE", "DISTINCT", "LIMIT", "C", "SELECT DISTINCT eliminates duplicate rows in the output.", "Easy", 0),
        ("Why does `SELECT dept, COUNT(*) FROM emp WHERE COUNT(*) > 5 GROUP BY dept` fail?", "COUNT(*) cannot be used with GROUP BY", "Aggregate functions cannot appear in a WHERE clause", "SELECT must come after ORDER BY", "dept cannot be selected", "B", "Group-level conditions like COUNT(*) > 5 must be placed in HAVING, not WHERE.", "Medium", 1),
        ("Which operator is used in SQL to test whether a column value is missing?", "col = NULL", "col == NULL", "col IS NULL", "col EQUALS NULL", "C", "In SQL three-valued logic, NULL comparisons use IS NULL or IS NOT NULL.", "Easy", 1),
    ],
    "Joins": [
        ("Which join returns all rows from the left table and matching rows from the right table (or NULL if no match)?", "INNER JOIN", "LEFT OUTER JOIN", "RIGHT OUTER JOIN", "CROSS JOIN", "B", "LEFT JOIN keeps every row from the left table regardless of whether a match exists in the right table.", "Easy", 0),
        ("What does an INNER JOIN return when two tables have no matching keys?", "All rows from both tables", "Only rows from the left table", "An empty result set", "A Cartesian product", "C", "INNER JOIN only outputs pairs of rows that satisfy the join predicate.", "Easy", 0),
        ("Which join produces a Cartesian product of two tables if no filter is applied?", "SELF JOIN", "NATURAL JOIN", "CROSS JOIN", "LEFT JOIN", "C", "CROSS JOIN pairs every row of table A with every row of table B (|A| x |B| rows).", "Medium", 0),
        ("When using a LEFT JOIN between Students (left) and Enrollments (right), how can you find students with NO enrollments?", "WHERE Enrollments.student_id = 0", "WHERE Enrollments.student_id IS NULL", "WHERE Students.student_id IS NULL", "Use INNER JOIN instead", "B", "Unmatched left rows receive NULL for all right-table columns, so checking right_key IS NULL isolates unmatched records.", "Medium", 1),
        ("What is a Self Join?", "Joining a table with an external CSV", "Joining a table to itself using table aliases", "A join without an ON condition", "A join that deletes duplicate rows", "B", "A Self Join joins a table to itself (e.g., employees to their managers) using distinct aliases.", "Easy", 1),
    ],
    "Functional Dependencies": [
        ("What does the functional dependency X -> Y mean?", "X is always greater than Y", "Each value of X uniquely determines at most one value of Y", "Y determines X", "X and Y must have the same data type", "B", "If two tuples have identical X values, they must have identical Y values.", "Easy", 0),
        ("How do you verify whether attribute set K is a superkey of relation R?", "Check if K has only one attribute", "Compute the closure K+ and verify it contains all attributes of R", "Check if K appears in another table", "Count the rows in R", "B", "By definition, K is a superkey if K+ (its attribute closure) equals the full set of attributes of R.", "Medium", 0),
        ("Given A -> B and B -> C, which Armstrong axiom lets you infer A -> C?", "Reflexivity", "Augmentation", "Transitivity", "Decomposition", "C", "The Transitivity rule states that if X -> Y and Y -> Z, then X -> Z.", "Easy", 0),
        ("When is a functional dependency X -> Y considered trivial?", "When Y is a subset of X", "When X is empty", "When Y has numeric values", "When X is a primary key", "A", "By reflexivity, if Y is a subset of X, X -> Y always holds trivially.", "Medium", 1),
        ("What distinguishes a Candidate Key from a general Superkey?", "A candidate key allows NULLs", "A candidate key is a minimal superkey with no redundant attributes", "A candidate key always has 2 columns", "There is no difference", "B", "Removing any attribute from a candidate key causes it to lose the superkey property.", "Medium", 1),
    ],
    "Normalization": [
        ("Which normal form eliminates partial dependencies on a composite primary key?", "1NF", "2NF", "3NF", "UNF", "B", "2NF requires every non-prime attribute to be fully functionally dependent on the whole candidate key (no partial dependencies).", "Medium", 0),
        ("What condition defines Third Normal Form (3NF) violation for a non-prime attribute?", "Multivalued cell", "Transitive dependency from a key through a non-prime attribute", "Having more than 5 columns", "Using an auto-increment ID", "B", "3NF eliminates transitive dependencies (Key -> Non-Prime A -> Non-Prime B).", "Medium", 0),
        ("Why is Boyce-Codd Normal Form (BCNF) stricter than 3NF?", "BCNF requires every determinant of a non-trivial FD to be a superkey", "BCNF forbids foreign keys", "BCNF allows repeating groups", "BCNF only applies to 2-column tables", "A", "In BCNF, for every non-trivial X -> Y, X must be a superkey (3NF permits Y to be prime).", "Hard", 0),
        ("A table stores `StudentID -> AdvisorName` and `AdvisorName -> AdvisorPhone`, where `StudentID` is the primary key. Which normal form is violated?", "1NF", "2NF", "3NF (transitive dependency)", "None, it is in BCNF", "C", "AdvisorPhone depends transitively on StudentID via non-prime AdvisorName, violating 3NF.", "Medium", 1),
        ("What is the fundamental requirement of First Normal Form (1NF)?", "All attributes must contain atomic (indivisible) values", "All columns must be integers", "Every table must have a composite key", "Zero foreign keys", "A", "1NF disallows multi-valued cells or nested repeating groups.", "Easy", 1),
    ],
    "Transactions": [
        ("Which letter in ACID guarantees that a transaction executes completely or has no effect at all?", "Consistency", "Isolation", "Atomicity", "Durability", "C", "Atomicity ensures all-or-nothing execution via commit or rollback.", "Easy", 0),
        ("What does the 'Durability' property guarantee?", "Transactions run in parallel", "Once committed, changes survive system crashes", "Read queries never block", "Tables stay in 3NF", "B", "Durability ensures committed data is persisted (e.g., via write-ahead logs) even after power loss.", "Easy", 0),
        ("What concurrency anomaly occurs when Transaction T1 reads uncommitted data written by T2, which later rolls back?", "Phantom Read", "Dirty Read", "Lost Update", "Deadlock", "B", "Reading uncommitted data from another transaction that aborts is a Dirty Read.", "Medium", 0),
        ("Which isolation level is the strictest and prevents dirty reads, non-repeatable reads, and phantom reads?", "Read Uncommitted", "Read Committed", "Repeatable Read", "Serializable", "D", "Serializable executes transactions as if they ran in a strict serial order, preventing all read anomalies.", "Medium", 1),
        ("What happens when a transaction encounters an error and executes ROLLBACK?", "Only the last row is saved", "All modifications made by that transaction are undone", "The database drops the table", "It automatically commits partial work", "B", "ROLLBACK restores the database to the consistent state prior to the transaction's start.", "Easy", 1),
    ],
    "Indexing": [
        ("Which data structure is most commonly used for general-purpose SQL database indexes?", "Linked List", "B+ Tree", "Stack", "Queue", "B", "B+ Trees stay balanced, support both exact lookups and range queries in O(log N), and store data pointers in leaves.", "Easy", 0),
        ("What is the primary trade-off of creating many indexes on a table?", "SELECT queries become slower", "INSERT, UPDATE, and DELETE operations become slower due to index maintenance", "Foreign keys stop working", "Primary keys become non-unique", "B", "Every write operation must update both the table and all associated indexes.", "Medium", 0),
        ("How many clustered indexes can a single database table typically have?", "Unlimited", "At most one, because it defines the physical storage order of rows", "At least three", "Zero", "B", "A clustered index dictates the physical sort order of rows in the table, so there can be only one.", "Medium", 0),
        ("Without an index on `email`, what must the DBMS do for `WHERE email = 'a@b.com'`?", "O(1) hash jump", "O(N) full table scan", "O(log N) binary search automatically", "Skip the query", "B", "Without an index on an unsorted heap table, the engine scans every row sequentially.", "Easy", 1),
        ("Which type of query benefits LEAST from a standard Hash Index?", "Exact equality `id = 42`", "Range query `score BETWEEN 50 AND 80`", "Unique key lookup", "Point lookup", "B", "Hash indexes support fast O(1) equality checks but cannot efficiently scan ordered ranges like B+ Trees.", "Medium", 1),
    ],
    "Arrays": [
        ("What is the time complexity to access element `arr[i]` in a standard array?", "O(1)", "O(log N)", "O(N)", "O(N^2)", "A", "Contiguous memory allows direct address calculation in O(1) constant time.", "Easy", 0),
        ("What is the worst-case time complexity of inserting an element at index 0 of an array of size N?", "O(1)", "O(log N)", "O(N)", "O(N log N)", "C", "All N existing elements must be shifted one position to the right, taking O(N) time.", "Easy", 0),
        ("Why do dynamic arrays (like Python lists) double capacity when full?", "To guarantee O(1) amortized append time", "To sort elements automatically", "To prevent memory allocation", "To act like a tree", "A", "Geometric resizing spreads occasional O(N) copy costs over N appends, yielding O(1) amortized append.", "Medium", 0),
        ("Which property makes arrays more cache-friendly than linked lists?", "Dynamic node allocation", "Contiguous memory layout (spatial locality)", "Pointer chasing", "LIFO ordering", "B", "Contiguous elements fit into CPU cache lines, giving strong spatial locality.", "Medium", 1),
        ("If you frequently need random index access and rarely insert in the middle, which structure fits best?", "Singly Linked List", "Array", "Stack", "Queue", "B", "Arrays excel at O(1) random indexing.", "Easy", 1),
    ],
    "Linked Lists": [
        ("What is the time complexity to search for a value in an unsorted singly linked list of length N?", "O(1)", "O(log N)", "O(N)", "O(N^2)", "C", "Without random indexing, you must traverse nodes sequentially from the head in O(N).", "Easy", 0),
        ("What is the time complexity of inserting a new node at the head of a singly linked list?", "O(1)", "O(log N)", "O(N)", "O(N log N)", "A", "You only create the node, point its next to current head, and update head in O(1).", "Easy", 0),
        ("What extra advantage does a Doubly Linked List have over a Singly Linked List?", "Less memory per node", "O(1) random index access", "Bidirectional traversal and O(1) deletion given a node reference", "Automatic sorting", "C", "Each node stores both next and prev pointers, enabling backward traversal and O(1) self-removal.", "Medium", 0),
        ("What happens if you lose the `head` pointer of a singly linked list?", "The list reverses automatically", "You can no longer reach the nodes from the start", "The list becomes an array", "Nodes stay accessible in O(1)", "B", "In a singly linked list, `head` is the entry point to the entire chain of nodes.", "Easy", 1),
        ("How much extra pointer space does each node in a standard singly linked list store?", "0 pointers", "1 pointer (next)", "2 pointers (prev and next)", "N pointers", "B", "Each singly linked list node holds a data payload and one `next` reference.", "Easy", 1),
    ],
    "Stacks": [
        ("Which ordering principle governs a Stack?", "FIFO (First-In, First-Out)", "LIFO (Last-In, First-Out)", "Priority order", "Random order", "B", "The most recently pushed item is always the first one popped (LIFO).", "Easy", 0),
        ("Which data structure is used internally by CPUs/runtimes to manage recursive function calls?", "Queue", "Call Stack", "Hash Table", "Binary Search Tree", "B", "Function frames are pushed on call and popped on return via the Call Stack.", "Easy", 0),
        ("If you push 10, 20, 30 onto a stack and then pop twice, what remains on top?", "30", "20", "10", "Empty", "C", "First pop removes 30, second pop removes 20, leaving 10 at the top.", "Easy", 0),
        ("Which problem is classically solved in O(N) using a Stack?", "Finding shortest path in weighted graph", "Checking balanced parentheses `({[]})`", "Sorting a billion records on disk", "Indexing a database table", "B", "Opening brackets are pushed and matched against closing brackets popped from the top.", "Medium", 1),
        ("What is the time complexity of `push` and `pop` on a well-implemented stack?", "O(N)", "O(log N)", "O(1)", "O(N^2)", "C", "Both operations only touch the top of the stack in constant time O(1).", "Easy", 1),
    ],
    "Queues": [
        ("Which ordering principle governs a standard Queue?", "LIFO", "FIFO (First-In, First-Out)", "Sorted order", "Reverse order", "B", "Elements leave in the exact order they arrived (FIFO).", "Easy", 0),
        ("Why is a Circular Queue preferred over a naive linear array queue?", "It sorts items automatically", "It reuses freed slots at the front without shifting elements", "It uses recursion", "It allows random deletion", "B", "Modulo index wrapping reuses empty front slots while keeping enqueue and dequeue O(1).", "Medium", 0),
        ("Which graph algorithm relies directly on a Queue?", "Depth-First Search (DFS)", "Breadth-First Search (BFS)", "Binary Search", "Quicksort", "B", "BFS explores vertices level-by-level using a FIFO queue.", "Easy", 0),
        ("If A, B, C are enqueued in order and one item is dequeued, which item is removed?", "C", "B", "A", "None", "C", "A arrived first, so FIFO dequeue removes A first.", "Easy", 1),
        ("What is a Deque (Double-Ended Queue)?", "A queue that only holds numbers", "A structure supporting O(1) insertion and deletion at both front and rear", "A broken queue", "A binary tree", "B", "A deque generalizes both stacks and queues by allowing operations at both ends.", "Medium", 1),
    ],
    "Trees": [
        ("In a general tree with N nodes, how many edges does it have?", "N", "N - 1", "N + 1", "2N", "B", "Every connected acyclic graph (tree) with N vertices has exactly N - 1 edges.", "Easy", 0),
        ("Which traversal visits nodes in the order: Left subtree -> Root -> Right subtree?", "Preorder", "Inorder", "Postorder", "Level-order", "B", "Inorder traversal processes Left, then Root, then Right.", "Easy", 0),
        ("Which traversal visits the tree level by level from the root downward?", "Inorder", "Postorder", "Level-order (BFS)", "Preorder", "C", "Level-order traversal uses a queue to visit depth d before depth d+1.", "Easy", 0),
        ("What is a leaf node in a tree?", "The root node", "A node with zero children", "Any node with two children", "The node with the largest key", "B", "A leaf (external node) has no child nodes.", "Easy", 1),
        ("Which traversal is ideal for deleting/freeing all nodes of a tree safely from bottom up?", "Preorder", "Postorder (Left -> Right -> Root)", "Level-order", "Random order", "B", "Postorder deletes children before deleting the parent node.", "Medium", 1),
    ],
    "Binary Search Trees": [
        ("What property defines a Binary Search Tree (BST) at every node X?", "Left child > X and Right child < X", "All keys in left subtree < X < all keys in right subtree", "Both subtrees have equal height", "Every node has 2 children", "B", "BST ordering ensures left-subtree keys are smaller and right-subtree keys are larger.", "Easy", 0),
        ("Which traversal of a Binary Search Tree produces keys in sorted ascending order?", "Preorder", "Postorder", "Inorder", "Level-order", "C", "Inorder (Left, Node, Right) visits BST keys from smallest to largest.", "Easy", 0),
        ("What is the worst-case search time in an unbalanced BST of N nodes?", "O(1)", "O(log N)", "O(N)", "O(N log N)", "C", "Inserting sorted keys creates a skewed chain of height N, giving O(N) search.", "Medium", 0),
        ("What is the average-case search time complexity in a balanced BST?", "O(1)", "O(log N)", "O(N)", "O(N^2)", "B", "Each comparison eliminates half of the remaining subtree, yielding O(log N) height.", "Easy", 1),
        ("To find the minimum key in a non-empty BST, where do you traverse?", "Follow right children until NULL", "Follow left children until NULL", "Check the root only", "Use postorder traversal", "B", "Smaller keys always lie in the left subtree, so the leftmost node holds the minimum.", "Easy", 1),
    ],
    "Graphs": [
        ("Which graph representation takes O(V + E) space and is best for sparse graphs?", "Adjacency Matrix", "Adjacency List", "Truth Table", "Prefix Array", "B", "Adjacency Lists store only existing edges, using O(V + E) space vs O(V^2) for a matrix.", "Easy", 0),
        ("Which algorithm finds the shortest path (fewest edges) in an unweighted graph?", "DFS", "BFS", "Inorder traversal", "Binary search", "B", "BFS explores vertices in increasing order of edge distance from the source.", "Medium", 0),
        ("What data structure does iterative Depth-First Search (DFS) use?", "Queue", "Stack", "Min-Heap", "Hash Set only", "B", "DFS follows paths as deep as possible using a Stack (or call stack recursion).", "Easy", 0),
        ("Why must BFS/DFS maintain a `visited` set on general graphs?", "To sort vertex labels", "To avoid infinite loops when the graph contains cycles", "To convert edges to trees", "To compute matrix products", "B", "Graphs can contain cycles, so tracking visited nodes prevents revisiting the same cycle endlessly.", "Easy", 1),
        ("In a directed graph, what is a Directed Acyclic Graph (DAG)?", "A graph where every node connects to itself", "A directed graph with no directed cycles", "An undirected tree", "A complete graph", "B", "DAGs have directed edges and zero cycles, making them ideal for prerequisite dependency graphs.", "Medium", 1),
    ],
    "Python Fundamentals": [
        ("Which Python collection is immutable after creation?", "list", "dict", "tuple", "set", "C", "Tuples cannot be modified in place after creation, unlike lists, dicts, and sets.", "Easy", 0),
        ("What is the average time complexity of checking `key in my_dict` in Python?", "O(N)", "O(log N)", "O(1)", "O(N^2)", "C", "Python dictionaries are implemented as hash tables, giving O(1) average lookup.", "Easy", 0),
        ("What does `[x * 2 for x in [1, 2, 3] if x > 1]` evaluate to?", "[2, 4, 6]", "[4, 6]", "[2, 4]", "[1, 2, 3]", "B", "Only elements > 1 (2 and 3) are kept and doubled to [4, 6].", "Easy", 0),
        ("What happens when you try to access a missing key `d['missing']` directly on a Python dict?", "Returns None", "Raises KeyError", "Returns 0", "Creates the key automatically", "B", "Bracket lookup raises KeyError; use `d.get('missing', default)` for safe fallback.", "Easy", 1),
        ("Why are Python sets useful when deduplicating items?", "They maintain sorted order", "Sets store only unique hashable items with O(1) average membership checks", "Sets allow duplicate keys", "Sets consume zero memory", "B", "A set automatically enforces uniqueness via hashing.", "Easy", 1),
    ],
    "Statistics": [
        ("Which measure of central tendency is most resistant to extreme outliers?", "Mean", "Median", "Range", "Variance", "B", "Median depends only on the middle rank, whereas Mean is pulled strongly by extreme values.", "Easy", 0),
        ("What does Standard Deviation measure?", "The middle value", "The average distance/spread of data points from the mean", "The highest value minus lowest", "The count of samples", "B", "Standard deviation is the square root of variance, expressed in the original data units.", "Easy", 0),
        ("If Pearson correlation between X and Y is -0.85, what does that indicate?", "No relationship", "Strong positive linear relationship", "Strong negative linear relationship", "X causes Y with 85% certainty", "C", "Values near -1 indicate a strong inverse linear association (correlation does not imply causation).", "Medium", 0),
        ("What is the median of `[10, 2, 8, 4, 6]`?", "4", "6", "8", "30", "B", "Sorted: [2, 4, 6, 8, 10]; the middle element is 6.", "Easy", 1),
        ("If all values in a dataset are identical (e.g., `[5, 5, 5, 5]`), what is the variance?", "5", "1", "0", "Undefined", "C", "Zero deviation from the mean yields a variance of 0.", "Easy", 1),
    ],
    "Probability": [
        ("What is the formula for conditional probability P(A | B) when P(B) > 0?", "P(A) + P(B)", "P(A and B) / P(B)", "P(A) * P(B)", "P(B) / P(A)", "B", "Conditioning restricts the sample space to B, so P(A|B) = P(A ∩ B) / P(B).", "Easy", 0),
        ("Two events A and B are independent if and only if:", "P(A and B) = 0", "P(A and B) = P(A) * P(B)", "P(A) + P(B) = 1", "P(A | B) = 0", "B", "Independence means knowing B occurred does not change the probability of A.", "Medium", 0),
        ("What does Bayes' Theorem compute?", "Sample variance", "Posterior probability P(H | E) from prior P(H) and likelihood P(E | H)", "Mean squared error", "Euclidean distance", "B", "Bayes' theorem updates prior probabilities with observed evidence.", "Medium", 0),
        ("If a fair 6-sided die is rolled, what is P(even number | number > 3)?", "1/2", "2/3", "1/3", "1/6", "B", "Numbers > 3 are {4, 5, 6} (size 3); even ones among them are {4, 6} (size 2), so 2/3.", "Medium", 1),
        ("Can a probability value ever be negative or greater than 1?", "Yes, up to 100", "No, valid probabilities always lie in [0, 1]", "Only for independent events", "Only in Bayes' theorem", "B", "By Kolmogorov's axioms, 0 <= P(E) <= 1.", "Easy", 1),
    ],
    "Machine Learning": [
        ("What characterizes Overfitting?", "High error on both training and test sets", "Very low training error but high error on unseen test data", "Zero training time", "Too few model parameters", "B", "Overfitting occurs when a model memorizes training noise instead of learning generalizable patterns.", "Easy", 0),
        ("Why must feature scaling or target encoding be fit ONLY on the training set?", "To make code longer", "To prevent data leakage from the test set into training", "To reduce training set size", "Because Scikit-learn requires test-only fit", "B", "Using test statistics during training leaks future/unseen information and inflates evaluation scores.", "Medium", 0),
        ("Why is chronological splitting critical for sequential student interaction data?", "Random splits leak future student answers into past feature engineering", "Chronological splits use more RAM", "Random splits always fail to run", "Chronological splits eliminate labels", "A", "Predicting future performance requires training on earlier interactions and testing on later ones.", "Medium", 0),
        ("Which situation indicates Underfitting?", "Train accuracy = 99%, Test accuracy = 62%", "Train accuracy = 55%, Test accuracy = 54% (model too simple)", "Train accuracy = 90%, Test accuracy = 88%", "Test accuracy = 100%", "B", "Both training and test accuracy are poor when a model has high bias / insufficient capacity.", "Easy", 1),
        ("What is the purpose of a separate validation/test split?", "Increasing training accuracy", "Estimating how well the model generalizes to unseen data", "Deleting missing rows", "Replacing labels", "B", "Held-out evaluation measures real-world generalization.", "Easy", 1),
    ],
    "Supervised Learning": [
        ("What distinguishes Supervised Learning from Unsupervised Learning?", "Supervised learning uses labeled input-output pairs (X, y)", "Supervised learning never uses features", "Unsupervised learning requires target labels", "Supervised learning only works on images", "A", "Supervised algorithms learn from ground-truth labels y.", "Easy", 0),
        ("Which supervised task predicts a continuous numerical quantity like house price?", "Clustering", "Regression", "Classification", "Dimensionality Reduction", "B", "Regression predicts continuous values; Classification predicts discrete categories.", "Easy", 0),
        ("In SmartRecall AI's ASSISTments pipeline, what is the supervised target `y`?", "Student's user_id", "Next chronological interaction correctness (0 or 1)", "Total number of columns", "Database primary key", "B", "The model predicts binary correctness (1 = correct, 0 = incorrect) of the next interaction.", "Medium", 0),
        ("Which metric is appropriate for evaluating a Regression model?", "Confusion Matrix", "Mean Squared Error (MSE) / RMSE", "ROC-AUC", "Silhouette Score", "B", "MSE, RMSE, MAE, and R^2 evaluate continuous regression predictions.", "Easy", 1),
        ("In `X` and `y` for supervised learning, what does `X` represent?", "The ground-truth target labels", "The matrix of input predictive features", "The test predictions only", "The SQLite database path", "B", "X holds the input feature vectors used to predict target y.", "Easy", 1),
    ],
    "Classification": [
        ("How does a Random Forest Classifier reduce overfitting compared to a single deep Decision Tree?", "By training only on 1 row", "By averaging predictions across many trees trained on bootstrap samples and random feature subsets", "By removing all features", "By using linear regression only", "B", "Bagging + random feature subsampling decorrelates trees and dramatically reduces variance.", "Medium", 0),
        ("Why can Accuracy be misleading on an imbalanced dataset (e.g., 95% positive)?", "Accuracy cannot be computed for binary data", "A naive model predicting all positive gets 95% accuracy while missing every negative case", "Accuracy is always 0", "Precision equals 100%", "B", "Precision, Recall, F1, and ROC-AUC reveal performance on minority and error classes.", "Medium", 0),
        ("What does ROC-AUC = 0.50 signify?", "Perfect classification", "Model performs no better than random guessing", "100% precision", "Zero false positives", "B", "The diagonal ROC curve (AUC = 0.5) corresponds to random chance.", "Easy", 0),
        ("Which metric measures: of all items predicted Positive, how many were actually Positive?", "Recall", "Precision", "Specificity", "Support", "B", "Precision = TP / (TP + FP).", "Easy", 1),
        ("What does `model.predict_proba(X)[:, 1]` return in Scikit-learn?", "Hard 0/1 class labels", "Estimated probability of belonging to positive class 1", "Feature importances", "Confusion matrix", "B", "predict_proba returns class probabilities; column 1 corresponds to the positive class.", "Easy", 1),
    ],
}


CONCEPT_ALIASES: Dict[str, str] = {
    "Database Fundamentals": "rdbms, relational model, primary key, foreign key, schema, tuple",
    "SQL Basics": "structured query language, select, group by, having, where",
    "Joins": "inner join, left join, outer join, cross join, self join",
    "Functional Dependencies": "fd, attribute closure, superkey, candidate key, armstrong axioms",
    "Normalization": "1nf, 2nf, 3nf, bcnf, normal forms, anomalies",
    "Transactions": "acid, atomicity, isolation, durability, rollback, dirty read",
    "Indexing": "b+ tree, hash index, clustered index, query optimization",
    "Arrays": "contiguous array, dynamic array, list, indexing, random access",
    "Linked Lists": "singly linked list, doubly linked list, nodes, pointers",
    "Stacks": "lifo, call stack, push, pop, parentheses matching",
    "Queues": "fifo, circular queue, deque, bfs queue",
    "Trees": "binary tree, preorder, inorder, postorder, level order, leaf",
    "Binary Search Trees": "bst, sorted tree, ordered tree, inorder traversal",
    "Graphs": "dag, bfs, dfs, adjacency list, adjacency matrix, vertices, edges",
    "Python Fundamentals": "python, list comprehension, dict, tuple, set",
    "Statistics": "mean, median, variance, standard deviation, correlation",
    "Probability": "bayes theorem, conditional probability, independence",
    "Machine Learning": "overfitting, underfitting, data leakage, generalization, bias variance",
    "Supervised Learning": "regression, classification, labeled data, mse, rmse",
    "Classification": "random forest, logistic regression, roc auc, precision, recall, f1",
}


def _ensure_aliases(db_path: Path | None = None) -> None:
    """Backfill concept aliases on existing SQLite databases."""
    with db.get_connection(db_path) as conn:
        for cname, alias_str in CONCEPT_ALIASES.items():
            conn.execute(
                "UPDATE concepts SET aliases = ? WHERE concept_name = ? AND (aliases IS NULL OR aliases = '')",
                (alias_str, cname),
            )


def seed_database(db_path: Path | None = None) -> None:
    """Initialize schema and seed subjects, concepts, dependencies, questions, and demo students."""
    db.init_db(db_path)

    existing_subjects = db.get_subjects(db_path)
    if existing_subjects:
        _ensure_aliases(db_path)
        return

    subject_ids: Dict[str, int] = {}
    for name, desc, icon in SUBJECTS_DATA:
        subject_ids[name] = db.add_subject(name, desc, icon, db_path=db_path)

    concept_ids: Dict[str, int] = {}
    for subj_name, cname, desc, expl, diff, mins in CONCEPTS_DATA:
        cid = db.add_concept(
            subject_id=subject_ids[subj_name],
            concept_name=cname,
            description=desc,
            learning_explanation=expl,
            difficulty_level=diff,
            estimated_minutes=mins,
            aliases=CONCEPT_ALIASES.get(cname, ""),
            db_path=db_path,
        )
        concept_ids[cname] = cid

    for cname, prereq_name in DEPENDENCIES_DATA:
        if cname in concept_ids and prereq_name in concept_ids:
            db.add_dependency(concept_ids[cname], concept_ids[prereq_name], weight=1.0, db_path=db_path)

    for cname, q_list in QUESTIONS_BANK.items():
        cid = concept_ids[cname]
        for q_text, a, b, c, d, corr, expl, diff, is_rec in q_list:
            db.add_question(
                concept_id=cid,
                question_text=q_text,
                option_a=a,
                option_b=b,
                option_c=c,
                option_d=d,
                correct_option=corr,
                explanation=expl,
                difficulty=diff,
                is_recovery=is_rec,
                db_path=db_path,
            )

    # Create demo student accounts for instant evaluation
    demo_sid = db.create_user(
        username="demo_student",
        full_name="Aarav Sharma",
        email="aarav.demo@smartrecall.edu",
        password="Student@123",
        db_path=db_path,
    )
    second_sid = db.create_user(
        username="ananya_s",
        full_name="Ananya Verma",
        email="ananya.demo@smartrecall.edu",
        password="Student@123",
        db_path=db_path,
    )

    # Seed realistic initial application-level quiz attempts for demo students
    # (illustrating weak prerequisites e.g. Functional Dependencies -> Normalization)
    now = datetime.now(timezone.utc)
    demo_attempts_spec = [
        # Aarav: strong in Database Fundamentals & Arrays, weak in Functional Dependencies & Normalization
        ("Database Fundamentals", [1, 1, 1], 4),
        ("SQL Basics", [1, 1, 0], 3),
        ("Functional Dependencies", [0, 0, 1, 0], 2),
        ("Normalization", [0, 0, 0], 1),
        ("Arrays", [1, 1, 1], 3),
        ("Trees", [1, 0, 1], 2),
        ("Graphs", [0, 0, 1], 0),
        ("Python Fundamentals", [1, 1, 1], 2),
        ("Probability", [0, 1, 0], 1),
    ]
    for cname, outcomes, days_ago in demo_attempts_spec:
        cid = concept_ids[cname]
        qs = db.get_questions_for_concept(cid, include_recovery=False, db_path=db_path)
        for idx, is_corr in enumerate(outcomes):
            if idx >= len(qs):
                break
            q = qs[idx]
            sel = q["correct_option"] if is_corr else ("A" if q["correct_option"] != "A" else "B")
            ts = (now - timedelta(days=days_ago, minutes=15 - idx * 3)).strftime("%Y-%m-%d %H:%M:%S")
            db.record_quiz_attempt(
                student_id=demo_sid,
                concept_id=cid,
                question_id=q["question_id"],
                selected_option=sel,
                is_correct=is_corr,
                attempt_number=1 if is_corr else 2,
                hint_count=0 if is_corr else 1,
                response_time_ms=14000 if is_corr else 32000,
                quiz_type="standard",
                attempted_at=ts,
                db_path=db_path,
            )

    _ensure_aliases(db_path)

    # Ananya: good overall except Joins and Classification
    ananya_spec = [
        ("Database Fundamentals", [1, 1, 1], 3),
        ("SQL Basics", [1, 0, 1], 2),
        ("Joins", [0, 0, 1], 1),
        ("Python Fundamentals", [1, 1, 1], 2),
        ("Statistics", [1, 1, 1], 2),
        ("Supervised Learning", [1, 0, 1], 1),
        ("Classification", [0, 1, 0], 0),
    ]
    for cname, outcomes, days_ago in ananya_spec:
        cid = concept_ids[cname]
        qs = db.get_questions_for_concept(cid, include_recovery=False, db_path=db_path)
        for idx, is_corr in enumerate(outcomes):
            if idx >= len(qs):
                break
            q = qs[idx]
            sel = q["correct_option"] if is_corr else ("A" if q["correct_option"] != "A" else "B")
            ts = (now - timedelta(days=days_ago, minutes=10 - idx * 2)).strftime("%Y-%m-%d %H:%M:%S")
            db.record_quiz_attempt(
                student_id=second_sid,
                concept_id=cid,
                question_id=q["question_id"],
                selected_option=sel,
                is_correct=is_corr,
                attempt_number=1,
                hint_count=0,
                response_time_ms=16000 if is_corr else 28000,
                quiz_type="standard",
                attempted_at=ts,
                db_path=db_path,
            )

    _ensure_aliases(db_path)
