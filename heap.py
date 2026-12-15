class MaxHeap:
    def __init__(self):
        self.a = []  # list of (score, item)

    def __len__(self):
        return len(self.a)

    def insert(self, score, item):
        self.a.append((score, item))
        i = len(self.a) - 1
        while i > 0:
            p = (i - 1) // 2
            if self.a[i][0] > self.a[p][0]:
                self.a[i], self.a[p] = self.a[p], self.a[i]
                i = p
            else:
                break

    def extract_max(self):
        if not self.a:
            return None
        top = self.a[0]
        last = self.a.pop()
        if self.a:
            self.a[0] = last
            i, n = 0, len(self.a)
            while True:
                l, r, big = 2 * i + 1, 2 * i + 2, i
                if l < n and self.a[l][0] > self.a[big][0]:
                    big = l
                if r < n and self.a[r][0] > self.a[big][0]:
                    big = r
                if big == i:
                    break
                self.a[i], self.a[big] = self.a[big], self.a[i]
                i = big
        return top