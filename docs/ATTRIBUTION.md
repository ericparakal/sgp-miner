# SGP-Miner
## Scientific Foundations, Attribution and Acknowledgements

### 1. Introduction

SGP-Miner is a standalone software implementation of established mathematical and scientific principles in Formal Concept Analysis, pattern structures, concept stability, graph theory and stable graph-pattern mining.

The software is designed as a configurable, domain-independent and dataset-independent computational tool for scientific research, structured data analysis and integration into research pipelines.

Its scientific foundations draw substantially upon the research of Professor S. O. Kuznetsov and his collaborators, together with the foundational contributions of other researchers in Formal Concept Analysis and graph-pattern mining.

### 2. Formal Concept Analysis

The mathematical framework of formal concepts, extents, intents, closure systems and concept lattices draws upon the foundational work of Bernhard Ganter and Rudolf Wille [1].

The research of Professor S. O. Kuznetsov and his collaborators further develops this framework in directions relevant to structured object descriptions, concept stability and stable-pattern mining.

### 3. Pattern Structures and Projections

The mathematical foundations for representing and analysing complex object descriptions through pattern structures draw upon the work of Bernhard Ganter and S. O. Kuznetsov [2].

Subsequent research by A. Buzmakov, S. O. Kuznetsov and A. Napoli develops the theoretical framework of pattern-structure projections [7].

These contributions provide important mathematical foundations for analysing structured descriptions, including labelled graphs.

### 4. Concept Stability

The mathematical foundations of concept stability draw particularly upon the pioneering research of Professor S. O. Kuznetsov [3, 4].

His contributions provide a theoretical basis for understanding the robustness of formal concepts with respect to changes in their supporting object populations.

Concept stability constitutes an important scientific foundation of stable-pattern analysis.

### 5. Δ-Stability and Scalable Stability Estimation

The theoretical foundations of Δ-measures and scalable concept-stability estimation draw upon the joint research of A. Buzmakov, S. O. Kuznetsov and A. Napoli [5].

For a concept c and a direct descendant d, the extent difference is expressed as:

Δ(c, d) = |Ext(c) \ Ext(d)|.

The minimum of these differences over the direct descendants provides the basis of the corresponding Δ-measure.

These mathematical contributions support the identification and selection of stable patterns according to specified stability thresholds.

### 6. Projection-Based Stable-Pattern Mining

The theoretical foundations of projection-based pattern mining under nonmonotonic constraints draw upon the research of A. Buzmakov, S. O. Kuznetsov and A. Napoli [6, 7].

Their contributions establish important mathematical principles for stable-pattern discovery and the use of projections in structured pattern spaces.

### 7. Subsample-Stable Graph Patterns

The mathematical foundations of subsample-stable graph-pattern mining draw particularly upon the joint research of A. Buzmakov, S. O. Kuznetsov and A. Napoli [8].

This research provides a theoretical basis for identifying stable patterns within collections of labelled graphs.

These principles constitute a central scientific foundation of SGP-Miner.

### 8. Graph-Pattern Enumeration

The enumeration and representation of connected labelled graph patterns draw upon established mathematical principles of graph theory, graph representation and frequent-pattern mining.

SGP-Miner provides computational facilities for graph-pattern enumeration and subsequent stable-pattern analysis within its own software architecture.

### 9. Software Implementation

SGP-Miner implements these established scientific principles through a C++ computational engine and Python interfaces.

The software provides facilities for configurable graph-pattern mining, stable-pattern selection, formal concept analysis, result management and integration into scientific research pipelines.

The project does not claim authorship of the underlying mathematical theories.

### 10. Scientific Acknowledgements

The project gratefully acknowledges the substantial scientific and mathematical contributions of Professor S. O. Kuznetsov, particularly in Formal Concept Analysis, pattern structures, concept stability, projection-based pattern mining and stable graph-pattern analysis.

The important contributions of A. Buzmakov and A. Napoli, including their joint research with Professor S. O. Kuznetsov, are gratefully acknowledged.

The foundational contributions of Bernhard Ganter and Rudolf Wille, together with those of other researchers whose published work supports these scientific disciplines, are also gratefully acknowledged.

### 11. Scientific References

[1] B. Ganter, R. Wille. *Formal Concept Analysis: Mathematical Foundations.* Springer, 1999.

[2] B. Ganter, S. O. Kuznetsov. Pattern Structures and Their Projections. In *ICCS 2001*, LNCS (LNAI) 2120, pp. 129–142. Springer, 2001. doi:10.1007/3-540-44583-8_10

[3] S. O. Kuznetsov. Stability as an Estimate of the Degree of Substantiation of Hypotheses on the Basis of Operational Similarity. *Automatic Documentation and Mathematical Linguistics (Nauch. Tekh. Inf. Ser. 2)* 24(6), 62–75, 1990.

[4] S. O. Kuznetsov. On stability of a formal concept. *Annals of Mathematics and Artificial Intelligence* 49(1–4), 101–115, 2007.

[5] A. Buzmakov, S. O. Kuznetsov, A. Napoli. Scalable Estimates of Concept Stability. In *ICFCA 2014*, LNAI 8478, pp. 157–172. Springer, 2014. doi:10.1007/978-3-319-07248-7_12

[6] A. Buzmakov, S. O. Kuznetsov, A. Napoli. Fast Generation of Best Interval Patterns for Nonmonotonic Constraints. In *ECML PKDD 2015*, pp. 157–172. Springer, 2015. doi:10.1007/978-3-319-23525-7_10

[7] A. Buzmakov, S. O. Kuznetsov, A. Napoli. Revisiting Pattern Structure Projections. In *ICFCA 2015*, LNAI 9113, pp. 200–215. Springer, 2015. doi:10.1007/978-3-319-19545-2_13

[8] A. Buzmakov, S. O. Kuznetsov, A. Napoli. Efficient Mining of Subsample-Stable Graph Patterns. In *2017 IEEE 17th International Conference on Data Mining (ICDM)*, pp. 757–762. IEEE, 2017. doi:10.1109/ICDM.2017.88

### 12. Data

The examples and test datasets distributed with SGP-Miner are project-generated synthetic data.
