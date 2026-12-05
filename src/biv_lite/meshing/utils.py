import numpy as np
from scipy.interpolate import make_splrep
from scipy import optimize
from scipy.spatial import cKDTree


def flip_elements(mesh, material_id: int):
    mesh.elements[mesh.materials == material_id, :] = (
        np.array([mesh.elements[mesh.materials == material_id, 0],
                  mesh.elements[mesh.materials == material_id, 2],
                  mesh.elements[mesh.materials == material_id, 1]]).T)

    return mesh

def perinterp(x: np.array, y: np.array, k: int = 1):
    """Periodic 1D interpolation.

    :param x: x samples as 1D array
    :param y: y samples as 1D array
    :param k: number of samples to be replicated beginning & end

    :return: a function
    """

    # append the first k-sample to the end and last k-sample to the beginning
    xs = np.concat((x[-k:] - 1.0, x, 1.0 + x[:k]))
    ys = np.concat((y[-k:], y, y[:k]))

    # return the interpolation function
    return make_splrep(xs, ys)


def sort_consecutive_points(C):
    """Greedy nearest-neighbor ordering starting from point 0.
       Returns (indices, points_in_order)."""
    C = np.asarray(C)
    n = C.shape[0]

    out_idx = np.empty(n, dtype=np.int64)
    out_pts = np.empty_like(C)
    visited = np.zeros(n, dtype=bool)

    cur = 0
    out_idx[0] = cur
    out_pts[0] = C[cur]
    visited[cur] = True

    for k in range(1, n):
        unvis = ~visited
        # distances from current to all unvisited
        diff = C[unvis] - C[cur]
        i_local = np.argmin((diff * diff).sum(axis=1))
        # map local argmin back to global index
        cur = np.flatnonzero(unvis)[i_local]
        out_idx[k] = cur
        out_pts[k] = C[cur]
        visited[cur] = True

    return out_idx.tolist(), out_pts



def generate_2Delipse_by_vectors(t, center, radii, rotation=None):
    """ This function generates points on elipse
        Input:
            t: point's angle on the circle
            v: small axis vector
            u: large axis vector
            r: radii, if scalar estimates an cirle
            C: center of the elipse
        Output:
            P_circle: points on ellipse/circle if r is scalar
    """
    if np.isscalar(radii):
        radii = [radii, radii]
    if rotation is None:
        rotation = np.array([[1, 0], [0, 1]])

    x = radii[0] * np.cos(t)
    y = radii[1] * np.sin(t)
    for i in range(len(x)):
        [x[i], y[i]] = np.dot([x[i], y[i]], rotation) + center
    return np.array([x, y]).T


def rodrigues_rot(P, n0, n1):
    """ This function rotates data based on a starting and ending vector. Rodrigues rotation is used
        to project 3D points onto a fitting plane and get their 2D X-Y coords in the coord system of the plane
        Input:
            P: 3D points
            n0: plane normal
            n1: normal of the new XY coordinates system
        Output:
            P_rot: rotated points

    """
    # If P is only 1d np.array (coords of single point), fix it to be matrix
    if P.ndim == 1:
        P = P[np.newaxis, :]

    # Get vector of rotation k and angle theta
    n0 = n0 / np.linalg.norm(n0)
    n1 = n1 / np.linalg.norm(n1)
    k = np.cross(n0, n1)
    k = k / np.linalg.norm(k)
    theta = np.arccos(np.dot(n0, n1))

    # Compute rotated points
    P_rot = np.zeros((len(P), 3))
    for i in range(len(P)):
        P_rot[i] = P[i] * np.cos(theta) + np.cross(k, P[i]) * np.sin(theta) + k * np.dot(k, P[i]) * (1 - np.cos(theta))

    return P_rot

# Auxiliary functions
def fit_circle_2d(x, y, w=None):
    """ This function fits a circle to a set of 2D points
        Input:
            [x,y]: 2D points coordinates
            w: weights for points (optional)
        Output:
            [xc,yc]: center of the fitted circle
            r: radius of the fitted circle
    """

    if w is None:
        w = []
    x = np.array(x)
    y = np.array(y)
    A = np.array([x, y, np.ones(len(x))]).T
    b = x ** 2 + y ** 2

    # Modify A,b for weighted least squares
    if len(w) == len(x):
        W = np.diag(w)
        A = np.dot(W, A)
        b = np.dot(W, b)

    # Solve by method of least squares
    c = np.linalg.lstsq(A, b, rcond=None)[0]

    # Get circle parameters from solution c
    xc = c[0] / 2
    yc = c[1] / 2
    center = np.array([xc, yc])
    r = np.sqrt(c[2] + xc ** 2 + yc ** 2)
    return center, r


def apply_affine_to_points(affine_matrix, points_array):
    """ apply affine matrix to 3D points, only in-plane transformation is considered
        input:
            affine_matrix : 4x4 matrix describing the affine
                            transformation
            points_array: nx3 array with points coordinates
        output:
            y_points_array: nx2 array with points coordinate in the new
            position
     """
    points_array_4D = np.ones((len(points_array), 4))
    points_array_4D[:, 0:3] = points_array
    t_points_array = np.dot(points_array_4D, affine_matrix.T)
    t_points_array = t_points_array[:, 0:3] / (
        np.vstack((t_points_array[:, 3], t_points_array[:, 3], t_points_array[:, 3]))).T

    return t_points_array

def register_group_points_translation_only(source_points, target_points, slice_number,
                                           weights=None,
                                           exclude_outliers=False,
                                           norm=1):
    """ compute the optimal translation between two sets of grouped points
    each group for the source points will be projected into the corresponding
    group from target points
    input:
        source_points = array of nx2 arrays with points coordinates, moving
                        points
        target_points = array of nx2 arrays with points coordinates,
                        fixed points
    output: 2D translation vector
    """
    # this checks that the number of countours used is the same 
    if len(source_points) != len(target_points):
        return np.array([0, 0])

    def obj_function(x):
        f = 0
        nb = 0

        if norm not in [1, 2]:
            ValueError('Register group points: only norm 1 and 2 are '
                       'implemented')
            return

        for index, target in enumerate(target_points):

            # LDT: generate nearest neighbours tree
            tree = cKDTree(
                target)  # provides an index into a set of k-dimensional points which can be used to rapidly look up the nearest neighbors of any point.
            new_points = source_points[index] + np.array(x)
            # Query the kd-tree for the nearest neighbor, using euclidean distance.
            d, indx = tree.query(new_points, k=1, p=2)
            # output d is an array of distances to the nearest neighbor
            # print('d ', d, ' idx', indx)
            if exclude_outliers:
                d[d > 10] = 0

            nb = nb + len(d)

            # print('nb', nb)
            if weights is None:
                f = f + sum(np.power(d, norm))
            else:
                f = f + weights[index] * sum(np.power(d, norm))

        return np.sqrt(f / nb)

    t = optimize.fmin(func=obj_function, x0=[0, 0], disp=False)

    return t

def LineIntersection(ImagePositionPatient, ImageOrientationPatient, P0, P1):
    """ Find the intersection between line P0-P1 with the MRI image.
        Input:  
            P0 and P1 are both single vector of 3D coordinate points.
        Output: 
            P is the intersection point (if any, see below) on the image plane.
            P in 3D coordinate. Use M.PatientToImage for converting it into 2D coordinate.
                
        P will return empty if M is empty.
        P will also return empty if P0-P1 line is parallel with the image plane M.
        Adpted from Avan Suinesiaputra
    """
    # LDT (3/11/21): this is faster
    def cross(a, b):
        c = [a[1] * b[2] - a[2] * b[1],
             a[2] * b[0] - a[0] * b[2],
             a[0] * b[1] - a[1] * b[0]]

        return c

    normal = cross(ImageOrientationPatient[0:3], ImageOrientationPatient[3:6])
    u = P1 - P0
    nu = np.dot(normal, u)
    # nu = sum(map(mul, normal, u))

    if nu == 0.0:  # orthogonal vectors u belongs to the plane
        return P0

    s = (np.dot(np.array(normal).T, (ImagePositionPatient - P0))) / nu
    # s = sum(map(mul, np.array(normal).T, (ImagePositionPatient - P0)))/ nu

    P = P0 + s * u

    return P
