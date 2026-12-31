from m5.objects.Prefetcher import QueuedPrefetcher
from m5.params import Param, VectorParam


class CourseHybridPrefetcher(QueuedPrefetcher):
    type = "CourseHybridPrefetcher"
    cxx_class = "gem5::prefetch::CourseHybrid"
    cxx_header = "mem/cache/prefetch/course_hybrid.hh"
    predictors = VectorParam.QueuedPrefetcher([], "Tagged, Stride, BOP")
    mode = Param.Unsigned(0, "0 static, 1 PC gate, 2 split BOP, 3 unique, 4 output-only")
