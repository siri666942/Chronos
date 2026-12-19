import json
import sys

earlier = float(sys.argv[1])
later = float(sys.argv[2])
print(json.dumps({'return': round(later / earlier - 1.0, 6)}))
