CUDA ?= /usr/local/cuda
NVCC  := $(CUDA)/bin/nvcc
CUDA_INC := $(CUDA)/include
CUDA_LIB := $(CUDA)/lib64
CUPTI    := $(CUDA)/extras/CUPTI
# PTX target: JIT-compiled by the driver for the GPU actually used.
PTX_ARCH ?= compute_60
# Self-test is built for the local GPU; override e.g. TEST_ARCH=sm_80.
TEST_ARCH ?= native

all: build/libl2flush.so build/reuse_test

build/l2flush_kernel.ptx: l2flush_kernel.cu
	@mkdir -p build
	$(NVCC) -ptx -arch=$(PTX_ARCH) -O3 -o $@ $<

build/libl2flush.so: l2flush_inject.cpp build/l2flush_kernel.ptx
	g++ -O2 -std=c++17 -fPIC -shared -Wall -Wextra \
	    -I$(CUDA_INC) -I$(CUPTI)/include -Wa,-I,build -o $@ $< \
	    -L$(CUDA_LIB) -L$(CUPTI)/lib64 -Wl,-rpath,$(CUDA_LIB) -Wl,-rpath,$(CUPTI)/lib64 -lcupti -lcuda

build/reuse_test: test/reuse_test.cu
	@mkdir -p build
	$(NVCC) -O3 -arch=$(TEST_ARCH) -o $@ $<

clean:
	rm -rf build

.PHONY: all clean
