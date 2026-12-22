"""Independent numerical cases for the ten-question resource expansion.

Fixed inputs are bound to question text by answer_cases.json. This module
never reads the marked answer to obtain the expected result.
"""

import heapq
import ipaddress
import itertools
import math
import struct
from functools import lru_cache


def huffman_cost(weights):
    heap = list(weights)
    heapq.heapify(heap)
    total = 0
    while len(heap) > 1:
        weight = heapq.heappop(heap) + heapq.heappop(heap)
        total += weight
        heapq.heappush(heap, weight)
    return total


@lru_cache(None)
def btree_shapes(height, keys):
    if height == 1:
        return int(1 <= keys <= 3)
    total = 0
    for root_keys in range(1, 4):
        for sizes in itertools.product(range(1, keys), repeat=root_keys + 1):
            if sum(sizes) + root_keys == keys:
                total += math.prod(btree_shapes(height - 1, size) for size in sizes)
    return total


def lru_replacements(sequence, capacity):
    resident = {}
    replacements = 0
    for time, page in enumerate(sequence):
        if page not in resident and len(resident) == capacity:
            del resident[min(resident, key=resident.get)]
            replacements += 1
        resident[page] = time
    return replacements


def ds_cases():
    return [
        ('DS-seqlist-04', f'{len(range(4, 10))}个', 'enumerate shifted insertion suffix'),
        ('DS-seqlist-05', f'{len(range(9, 13))}个', 'enumerate shifted deletion suffix'),
        ('DS-seqlist-06', 200 + (6 - 1) * 8, 'address stride'),
        ('DS-queue-05', (3 - 9) % 12, 'circular queue distance'),
        ('DS-stack-applications-04', 8 - 3 * 2, 'postfix arithmetic'),
        ('DS-array-address-04', 400 + ((4 - 2) * 5 + 2 - (-1)) * 4, 'nonzero lower bounds'),
        ('DS-array-address-05', 200 + (1 * 4 + 2) * 2, 'column-major stride'),
        ('DS-array-address-07', f'{(1 * 3 + 2) * 4 + 3}个元素', 'flatten 3D index'),
        ('DS-matrix-storage-04', f'{sum(range(1, 8))}个元素', 'triangular cell enumeration'),
        ('DS-matrix-storage-06', sum(abs(i - j) <= 1 for i in range(6) for j in range(6)), 'tridiagonal cells'),
        ('DS-tree-04', 15 - 1, 'tree edges'),
        ('DS-tree-05', 20 - 4, 'forest edges'),
        ('DS-tree-06', f'{sum(3**i for i in range(4))}个结点', 'complete ternary tree layers'),
        ('DS-binary-04', f'{8 + 1}个', 'binary degree identity'),
        ('DS-binary-05', (31).bit_length(), 'complete binary tree height'),
        ('DS-binary-storage-04', 11 // 2, 'one-based parent'),
        ('DS-binary-storage-05', 2 * 4 + 2, 'zero-based right child'),
        ('DS-huffman-03', huffman_cost([2, 4, 5, 9]), 'priority-queue merge simulation'),
        ('DS-graph-04', math.comb(6, 2), 'unordered vertex pairs'),
        ('DS-adj-matrix-05', f'{math.comb(10, 2)}个位置', 'strict upper triangle'),
        ('DS-shortest-07', min(7, 2 + 3), 'enumerate the two directed paths'),
        ('DS-critical-06', max(8, 11), 'maximum source-to-sink path'),
        ('DS-sequential-search-04', sum(range(1, 10)) // 9, 'equal-probability comparisons'),
        ('DS-block-search-05', min((s for s in range(1, 82) if 81 % s == 0), key=lambda s: s + 81 // s), 'enumerate block divisors'),
        ('DS-binary-search-07', f'{(15).bit_length()}次', 'binary decision tree height'),
        ('DS-b-tree-04', sum(btree_shapes(h, 7) for h in range(1, 4)), 'enumerate equal-leaf-depth 4-order trees'),
        ('DS-bubble-07', math.comb(6, 2), 'count reverse-order inversions'),
        ('DS-selection-04', sum(range(8)), 'selection comparison sum'),
        ('DS-replacement-07', min(2 * (a + b) + c for a, b, c in itertools.permutations([2, 3, 7])), 'enumerate merge plans'),
    ]


def co_cases():
    bits = struct.unpack('!f', bytes.fromhex('47300000'))[0]
    return [
        ('CO-performance-05', f'{10**8 * 2 / (2 * 10**9):g}秒', 'cycles divided by clock rate'),
        ('CO-performance-06', f'{12 / 8:g}', 'elapsed time speedup'),
        ('CO-radix-05', int('110101', 2), 'binary place values'),
        ('CO-radix-06', format(0xB6, '08b'), 'hexadecimal conversion'),
        ('CO-radix-07', 2**8 - 1, 'unsigned maximum'),
        ('CO-radix-08', (4 + 1) / 8, 'binary fraction'),
        ('CO-signed-05', str(32777 % 65536 - 65536).replace('-', '−'), 'truncate to 16 bits and sign extend'),
        ('CO-signed-07', str(0xFE - 256).replace('-', '−'), 'signed byte interpretation'),
        ('CO-signed-09', f'{0x81}和{str(0x81 - 256).replace("-", "−")}', 'two interpretations of same bits'),
        ('CO-alu-07', format(0b1100 & 0b1010, '04b'), 'bitwise and'),
        ('CO-addsub-04', 160 - (160 - 256), 'mathematical versus wrapped result'),
        ('CO-addsub-06', int(250 + 10 > 255), 'unsigned carry out'),
        ('CO-float-format-04', f'{bits / 2**15:g}×2¹⁵', 'decode binary32 using struct'),
        ('CO-float-format-06', 130 - 127, 'exponent bias'),
        ('CO-hierarchy-07', f'{2 + (1 - 0.9) * 50:g}ns', 'AMAT with additional miss penalty'),
        ('CO-capacity-04', f'{32 // 8 * (16 // 8)}片', 'word and bit expansion'),
        ('CO-capacity-05', f'{(64 * 1024 - 1).bit_length()}根地址线', 'chip word address width'),
        ('CO-interleave-04', 10 % 4, 'low-order bank mapping'),
        ('CO-disk-05', f'{60 / 7200 / 2 * 1000:.2f}ms', 'half-revolution delay'),
        ('CO-cache-map-04', f'{int(math.log2(32))}位', 'block offset bits'),
        ('CO-cache-map-05', f'{int(math.log2(64))}位', 'line index bits'),
        ('CO-cache-map-06', 128 // 4, 'set count'),
        ('CO-virtual-05', f'{int(math.log2(4096))}位', 'page offset bits'),
        ('CO-instruction-06', f'{(32 - 8) // 2}位', 'equal address fields'),
        ('CO-addressing-06', 1000 + 6 * 4, 'scaled index'),
        ('CO-addressing-07', 200 - 12, 'specified PC-relative baseline'),
        ('CO-endian-05', f'0x{int.from_bytes(bytes([1, 2, 3, 4]), "big"):08X}', 'big-endian reconstruction'),
        ('CO-pipeline-04', f'{5 + 8 - 1}周期', 'pipeline fill and drain'),
        ('CO-parallel-07', 1 / 0.2, 'Amdahl infinite parallelism limit'),
    ]


def os_cases():
    return [
        ('OS-schedule-metrics-04', 14 - 2, 'turnaround interval'),
        ('OS-schedule-metrics-05', 15 / 5, 'normalized turnaround'),
        ('OS-classic-sync-04', f'{8 - 3}和{3}', 'unreserved empty and full slots'),
        ('OS-allocation-05', 2000 + 120, 'base and checked offset'),
        ('OS-allocation-08', f'{min(n for n in (100, 300, 200) if n >= 180)}KiB分区', 'best-fit enumeration'),
        ('OS-paging-04', f'{2500 // 1024}和{2500 % 1024}', 'page quotient and remainder'),
        ('OS-replacement-05', lru_replacements([0, 1, 2, 7, 0, 5, 3, 5, 0, 2, 7, 6], 4), 'timestamp-based LRU replacement count'),
        ('OS-file-layout-06', f'{1024 // 4}个地址', 'index entries per block'),
        ('OS-file-layout-07', f'{256 * 1024 // 1024}KiB数据', 'single-level indexed capacity'),
        ('OS-free-space-04', f'{4096 * 8 * 4096 // 2**20}MiB', 'bitmap-managed disk capacity'),
        ('OS-disk-schedule-06', min([20, 55, 80], key=lambda track: abs(track - 50)), 'shortest seek first'),
    ]


def cn_cases():
    return [
        ('CN-performance-04', f'{1200 * 8 / 12e6 * 1000:g}ms', 'serialization time'),
        ('CN-performance-05', f'{1000e3 / 2e8 * 1000:g}ms', 'propagation distance over speed'),
        ('CN-performance-06', f'{min(10, 20, 5)}Mbit/s', 'bottleneck capacity'),
        ('CN-signals-04', f'{int(math.log2(16))}比特', 'bits per signal state'),
        ('CN-signals-05', f'{2000 * 3}bit/s', 'symbols times bits per symbol'),
        ('CN-capacity-04', f'{2 * 3 * math.log2(4):g}kbit/s', 'Nyquist bound'),
        ('CN-capacity-05', f'{10 * math.log10(1000):g}dB', 'power-ratio decibels'),
        ('CN-capacity-07', f'{math.log2(1 + 15):g}kbit/s', 'Shannon capacity'),
        ('CN-encoding-07', f'{int(math.log2(4))}比特', 'QPSK symbol information'),
        ('CN-correct-04', f'{4 - 1}位错误', 'minimum distance detection guarantee'),
        ('CN-correct-05', 2 * 3 + 1, 'required correction distance'),
        ('CN-correct-07', sum(a != b for a, b in zip('101101', '100001')), 'Hamming distance'),
        ('CN-stopwait-04', f'{0.8 / (0.8 + 0.2 + 0.8 + 0.2) * 100:g}%', 'stop-wait including ACK serialization'),
        ('CN-stopwait-07', f'{2 / (2 + 8) * 100:g}%', 'stop-wait negligible ACK duration'),
        ('CN-gbn-04', 2**5 - 1, 'GBN sequence-space bound'),
        ('CN-sr-04', f'{math.ceil(math.log2(2 * 10))}位', 'SR equal-window sequence bits'),
        ('CN-ipv4-06', f'{100 * 8}字节偏移', 'fragment offset units'),
        ('CN-subnet-04', ipaddress.ip_network('192.0.2.0/26').num_addresses - 2, 'ordinary IPv4 host capacity'),
        ('CN-subnet-05', ipaddress.ip_interface('192.168.1.77/26').network.network_address, 'masked network address'),
        ('CN-subnet-06', next(ipaddress.collapse_addresses([ipaddress.ip_network('192.168.8.0/24'), ipaddress.ip_network('192.168.9.0/24')])), 'CIDR aggregation'),
        ('CN-subnet-07', ipaddress.ip_network('0.0.0.0/27').netmask, 'prefix-to-netmask conversion'),
        ('CN-rip-06', 4 + 1, 'distance vector hop addition'),
        ('CN-tcp-stream-05', 100 + 200, 'next expected byte'),
        ('CN-tcp-connect-04', 5001 - (1000 + 1), 'SYN-consumed sequence space'),
        ('CN-tcp-window-05', f'{min(12, 8)}KiB', 'receive and congestion limits'),
        ('CN-tcp-window-07', f'{10 - 6}KiB', 'remaining send allowance'),
    ]


def calculations():
    rows = ds_cases() + co_cases() + os_cases() + cn_cases()
    return [dict(question_id=key,
                 computed_answer=f'{value:g}' if isinstance(value, float) else str(value),
                 method=method) for key, value, method in rows]
