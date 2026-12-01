<?php
namespace App\Repositories\Eloquent\API;

use App\Models\Product;
use App\Models\ProductCategory;
use App\Models\Section;
use App\Repositories\Contracts\API\ApiProductRepositoryInterface;
use App\Services\ML\RecommendationService;
use App\Services\Search\ElasticsearchService;
use Illuminate\Support\Facades\Cache;

class ApiProductRepository implements ApiProductRepositoryInterface
{
    protected $model;
    protected ?ElasticsearchService $elasticsearchService;
    protected ?RecommendationService $recommendationService;

    public function __construct(
        Product $model,
        ?ElasticsearchService $elasticsearchService = null,
        ?RecommendationService $recommendationService = null
    ) {
        $this->model = $model;
        $this->elasticsearchService = $elasticsearchService;
        $this->recommendationService = $recommendationService;
    }

    /**
     * Search products by title, description or category with Elasticsearch (falls back to MySQL)
     */
    public function search($query, $limit = 20)
    {
        // 1. Attempt Elasticsearch full-text fuzzy search if available
        if ($this->elasticsearchService) {
            $esResult = $this->elasticsearchService->search((string) $query, [], $limit);

            if ($esResult !== null) {
                $ids = $esResult['ids'] ?? [];

                if (empty($ids)) {
                    return collect([]);
                }

                $products = $this->model->with(['category', 'tags', 'productVariants.productAttribute', 'images', 'status'])
                    ->whereIn('id', $ids)
                    ->get();

                // Preserve Elasticsearch relevance ranking order
                $idMap = array_flip($ids);
                return $products->sortBy(fn($p) => $idMap[$p->id] ?? 9999)->values();
            }
        }

        // 2. Resilient Database Fallback
        return $this->model->with('status')
            ->where(function ($q) use ($query) {
                $q->where('name', 'like', "%{$query}%")
                    ->orWhere('description', 'like', "%{$query}%");
            })
            ->whereHas('status', function ($q) {
                $q->where('name', 'published'); // Only published products
            })
            ->with(['category', 'tags', 'productVariants.productAttribute', 'images'])
            ->limit($limit)
            ->get();
    }

    /**
     * Get all published products (paginated)
     * NO CACHE - Pagination with cache creates bugs
     */
    public function getAllPublished($perPage = 15)
    {

        return $this->model->with(['status', 'category', 'tags', 'productVariants.productAttribute'])
            ->whereHas('status', function ($q) {
                $q->where('name', 'published'); // Only published products
            })
            ->latest()
            ->paginate($perPage);
    }

    /**
     * Get a single product by ID with relations
     * ✅ GOOD CACHE - Product details rarely change, high cache hit rate
     */
    public function getById($id)
    {
        return $this->model
            ->with(['category', 'status', 'tags', 'productVariants.productAttribute', 'reviews', 'sections', 'images'])
            ->find($id);
    }

    /**
     * Get products by category (paginated) — includes child subcategories when a parent department is selected.
     * ⚠️ REMOVED CACHE - Pagination with cache is problematic
     */
    public function getByCategory($categoryId, $perPage = 12)
    {
        // Include the selected category AND any direct child subcategories
        $childIds = ProductCategory::where('parent_id', $categoryId)->pluck('id')->all();
        $categoryIds = array_merge([(int) $categoryId], $childIds);

        return $this->model
            ->whereIn('product_category_id', $categoryIds) // Filter 1: Parent + child categories
            ->whereHas('status', function ($q) {           // Filter 2: By status
                $q->where('name', 'published');                // Only published products
            })
            ->with(['category', 'tags', 'productVariants.productAttribute', 'status', 'images'])
            ->latest()
            ->paginate($perPage);
    }


    // public function getProductBySubCategory($subCategoryId, $perPage = 12)
    // {
    //     return $this->model
    //         ->where('product_sub_category_id', $subCategoryId) // Filter 1: By sub-category
    //         ->whereHas('status', function ($q) {        // Filter 2: By status
    //             $q->where('name', 'published');             // Only published products
    //         })
    //         ->with(['category', 'tags', 'productVariants.productAttribute', 'status']) // Load for filtered results
    //         ->latest()
    //         ->paginate($perPage);
    // }
    /**
     * Get products by remark/tag
     */
    public function getByRemark($remark, $limit = 20)
    {
        return $this->model
            ->whereHas('tags', function ($query) use ($remark) {
                $query->where('name', $remark);
            })
            ->whereHas('status', function ($q) {
                $q->where('name', 'published'); // Only published products
            })
            ->with(['category', 'tags', 'productVariants.productAttribute'])
            ->limit($limit)
            ->get();
    }

    /**
     * Get homepage sections with products
     * ✅ KEEP CACHE - Homepage changes infrequently
     */
    public function getHomepageSections()
    {
        return Cache::remember('api.sections.homepage', 900, function () { // 15 minutes
            $sections = Section::with(['products' => function ($q) {
                $q->whereHas('status', function ($q) {
                    $q->where('name', 'published'); // Only published products
                })
                    ->with(['category', 'tags', 'productVariants.productAttribute', 'status', 'images'])
                    ->limit(8);
            }])->get();

            $result = [];
            foreach ($sections as $section) {
                $result[$section->name] = $section->products;
            }

            return $result;
        });
    }

    /**
     * Get products by section
     * ✅ KEEP CACHE - Section products don't change often
     */
    public function getBySection($sectionId, $limit = 8)
    {
        $cacheKey = "api.products.section.{$sectionId}";

        // return Cache::remember($cacheKey, 1800, function () use ($sectionId, $limit) { // 30 minutes
        return $this->model
            ->whereHas('status', function ($q) {
                $q->where('name', 'published');
            })
            ->whereHas('sections', function ($q) use ($sectionId) {
                $q->where('section_id', $sectionId);
            })
            ->with(['category', 'tags', 'productVariants.productAttribute', 'status'])
            ->limit($limit)
            ->get();
        // });
    }

    /**
     * Get featured/top rated products
     * ✅ KEEP CACHE - Featured products change 1-2 times/day
     */
    public function getFeatured($limit = 10)
    {
        $featuredSection = Section::where('name', 'Featured')->first();
        if (! $featuredSection) {
            return collect(); //Return empty collection if section doesn't exist
        }
        // return Cache::remember('featured_products', 1800, function () use ($limit) { // 30 minutes
        return $this->model
            ->whereHas('status', function ($q) {
                $q->where('name', 'published');
            })
            ->with(['category', 'tags', 'productVariants.productAttribute'])
            ->limit($limit)
            ->get();
        // });
    }

public function getBySectionName($sectionName, $limit = 10)
{
    $section = Section::where('name', $sectionName)->first();

    if (!$section) {
        return collect();
    }

    return $this->model
        ->whereHas('status', function ($q) {
            $q->where('name', 'published');
        })
        ->whereHas('sections', function ($q) use ($section) {
            $q->where('section_id', $section->id);
        })
        ->with(['category', 'tags', 'productVariants.productAttribute'])
        ->limit($limit)
        ->get();
}

    /**
     * Get new/latest products
     * ✅ KEEP CACHE - New products added a few times/day
     */
    public function getLatest($limit = 10)
    {
        // return Cache::remember('latest_products', 1800, function () use ($limit) { // 30 minutes
        return $this->model
            ->whereHas('status', function ($q) {
                $q->where('name', 'published');
            })
            ->with(['category', 'tags', 'productVariants.productAttribute'])
            ->latest('created_at')
            ->limit($limit)
            ->get();
        // });
    }

    /**
     * Get best selling products
     * ✅ NEW CACHE - Best sellers change weekly/monthly
     */
    public function getBestSellers($limit = 10)
    {
        // return Cache::remember('best_sellers', 3600, function () use ($limit) { // 1 hour
        return $this->model
            ->whereHas('status', function ($q) {
                $q->where('name', 'published');
            })
        // ->orderByDesc('sales_count') // Assuming you have sales_count column
            ->with(['category', 'productVariants.productAttribute'])
            ->limit($limit)
            ->get();
        // });
    }

    /**
     * Get related products using the Hybrid ML Recommendation Engine
     * (TF-IDF Content + Item-Item Co-Purchase + Diversity Re-Ranking),
     * with automatic resilient fallback to same-category SQL query.
     */
    public function getRelatedProducts($productId, $limit = 6)
    {
        $product = $this->getById($productId);

        if (! $product) {
            return collect();
        }

        $mlRecs = $this->recommendationService?->getRecommendations((int) $productId, (int) $limit);

        if (is_array($mlRecs) && !empty($mlRecs)) {
            $metaById = [];
            $orderedIds = [];
            foreach ($mlRecs as $rec) {
                $id = (int) ($rec['product_id'] ?? 0);
                if ($id > 0 && $id !== (int) $productId) {
                    $orderedIds[] = $id;
                    $metaById[$id] = [
                        'hybrid_score' => $rec['hybrid_score'] ?? 0,
                        'content_score' => $rec['content_score'] ?? 0,
                        'copurchase_score' => $rec['copurchase_score'] ?? 0,
                        'match_pct' => $rec['match_pct'] ?? 0,
                        'reason' => $rec['reason'] ?? 'Similar product match',
                        'source' => 'ml_hybrid',
                    ];
                }
            }

            if (!empty($orderedIds)) {
                $idRank = array_flip($orderedIds);
                $mlProducts = $this->model
                    ->whereIn('id', $orderedIds)
                    ->whereHas('status', function ($q) {
                        $q->where('name', 'published');
                    })
                    ->with(['category', 'tags', 'productVariants.productAttribute', 'images', 'status'])
                    ->get()
                    ->sortBy(fn ($p) => $idRank[$p->id] ?? 9999)
                    ->values()
                    ->map(function ($p) use ($metaById) {
                        $p->setAttribute('ml_recommendation', $metaById[$p->id] ?? null);
                        return $p;
                    });

                if ($mlProducts->count() >= $limit) {
                    return $mlProducts->take($limit)->values();
                }

                // Backfill remaining slots from same category if any trained item was unpublished
                $excludeIds = array_merge([(int) $productId], $mlProducts->pluck('id')->all());
                $backfill = $this->model
                    ->where('product_category_id', $product->product_category_id)
                    ->whereNotIn('id', $excludeIds)
                    ->whereHas('status', function ($q) {
                        $q->where('name', 'published');
                    })
                    ->with(['category', 'tags', 'productVariants.productAttribute', 'images', 'status'])
                    ->limit($limit - $mlProducts->count())
                    ->get();

                return $mlProducts->concat($backfill)->values();
            }
        }

        // Resilient SQL fallback when ML microservice is offline or product is brand-new
        return $this->model
            ->where('product_category_id', $product->product_category_id)
            ->where('id', '!=', $productId)
            ->whereHas('status', function ($q) {
                $q->where('name', 'published');
            })
            ->with(['category', 'tags', 'productVariants.productAttribute', 'images', 'status'])
            ->limit($limit)
            ->get();
    }

    /**
     * Clear cache for a specific product
     */
    public function clearProductCache($productId)
    {
        // Clear individual product cache
        Cache::forget("product:{$productId}:v1");

        // Clear aggregated caches that might contain this product
        Cache::forget('featured_products');
        Cache::forget('latest_products');
        Cache::forget('best_sellers');
        Cache::forget('api.sections.homepage');

        // Note: We can't efficiently clear section caches without knowing all sections
        // Consider using cache tags if you need this
    }

    /**
     * Clear all product caches
     * Useful when bulk updating products
     */
    public function clearAllProductCaches()
    {
        Cache::forget('featured_products');
        Cache::forget('latest_products');
        Cache::forget('best_sellers');
        Cache::forget('api.sections.homepage');

        // Note: Individual product caches remain
        // Use cache:clear in production for full reset
    }
}
